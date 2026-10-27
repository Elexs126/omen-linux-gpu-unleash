// SPDX-License-Identifier: GPL-2.0
/* HP 8A1A AC-only CTGP/PPAB control. No EC or profile writes.
 * Preserve dstate/temperature bytes; restore original flag bytes on battery,
 * suspend, reboot, module unload, or an incompatible thermal profile.
 */
#include <linux/module.h>
#include <linux/acpi.h>
#include <linux/dmi.h>
#include <linux/slab.h>
#include <linux/wmi.h>
#include <linux/power_supply.h>
#include <linux/workqueue.h>
#include <linux/delay.h>
#include <linux/mutex.h>
#include <linux/suspend.h>
#include <linux/reboot.h>

struct hp_args { u32 signature, command, commandtype, datasize; u8 data[128]; };
struct hp_reply { u32 signature, code; };
static bool enabled=true;
module_param(enabled,bool,0400);
static u8 original_flags[2];
static bool changed,paused,initialized,thermal_hold;
static int last_result;
static DEFINE_MUTEX(control_lock);
static struct delayed_work control_work;

static int hp_query(u32 type,const void *payload,unsigned insize,void *response,unsigned outsize)
{
 struct hp_args args={.signature=0x55434553,.command=0x20008,.commandtype=type,.datasize=insize};
 struct acpi_buffer input={sizeof(args),&args},output={ACPI_ALLOCATE_BUFFER,NULL};
 union acpi_object *obj; struct hp_reply *reply; acpi_status status; int ret=-EIO;
 if (insize>sizeof(args.data)||outsize>sizeof(args.data))return -EINVAL;
 if(insize)memcpy(args.data,payload,insize);
 status=wmi_evaluate_method("5FB7F034-2C63-45E9-BE91-3D44E2C707E4",0,outsize>4?3:outsize?2:1,&input,&output);
 obj=output.pointer;
 if(ACPI_FAILURE(status)||!obj||obj->type!=ACPI_TYPE_BUFFER||obj->buffer.length<sizeof(*reply))goto out;
 reply=(struct hp_reply *)obj->buffer.pointer;
 if(reply->code||obj->buffer.length<sizeof(*reply)+outsize)goto out;
 if(outsize)memcpy(response,obj->buffer.pointer+sizeof(*reply),outsize);
 ret=0;
out:kfree(obj);return ret;
}
static int read_gpu(u8 *bytes){u8 zero[4]={0};return hp_query(0x21,zero,4,bytes,4);}
static int set_flags(u8 ctgp,u8 ppab)
{
 u8 gpu_now[4],target[4],verify[4];int ret;
 ret=read_gpu(gpu_now);if(ret)return ret;
 if(gpu_now[2]!=1||gpu_now[0]>1||gpu_now[1]>1)return -EOPNOTSUPP;
 if(gpu_now[0]==ctgp&&gpu_now[1]==ppab)return 0;
 memcpy(target,gpu_now,4);target[0]=ctgp;target[1]=ppab;
 ret=hp_query(0x22,target,4,NULL,0);if(ret)return ret;
 msleep(100);ret=read_gpu(verify);if(ret)return ret;
 return memcmp(target,verify,4)?-EIO:0;
}
static int restore_flags(void)
{
 int ret;if(!changed)return 0;
 ret=set_flags(original_flags[0],original_flags[1]);
 if(!ret){changed=false;pr_info("omen_ctgp: original GPU flags restored\n");}
 else pr_err_ratelimited("omen_ctgp: GPU flag restoration failed: %d\n",ret);
 return ret;
}
static int reconcile(void)
{
 u8 profile,gpu[4];int ret;
 if(paused||!enabled||thermal_hold||power_supply_is_system_supplied()<=0)return restore_flags();
 ret=ec_read(0x95,&profile);if(ret)return ret;
 if(profile!=0x30){ret=restore_flags();return ret?ret:-EAGAIN;}
 ret=read_gpu(gpu);if(ret)return ret;
 if(gpu[2]!=1||gpu[0]>1||gpu[1]>1)return -EOPNOTSUPP;
 if(gpu[0]==1&&gpu[1]==1)return 0;
 changed=true;
 ret=set_flags(1,1);
 if(!ret)pr_info("omen_ctgp: CTGP/PPAB enabled on AC; profile 0x30 retained\n");
 else restore_flags();
 return ret;
}
static int thermal_hold_set(const char *value,const struct kernel_param *kp)
{
 bool hold;int ret=kstrtobool(value,&hold);if(ret)return ret;
 mutex_lock(&control_lock);thermal_hold=hold;
 if(initialized){last_result=reconcile();ret=last_result;}
 mutex_unlock(&control_lock);return ret;
}
static const struct kernel_param_ops thermal_hold_ops={.set=thermal_hold_set,.get=param_get_bool};
module_param_cb(thermal_hold,&thermal_hold_ops,&thermal_hold,0600);
MODULE_PARM_DESC(thermal_hold,"Temporarily restore original CTGP/PPAB flags for external thermal protection");
static void worker(struct work_struct *work)
{
 mutex_lock(&control_lock);
 last_result=reconcile();
 if(last_result&&last_result!=-EAGAIN)pr_err_ratelimited("omen_ctgp: control error %d\n",last_result);
 if(!paused)schedule_delayed_work(&control_work,msecs_to_jiffies(5000));
 mutex_unlock(&control_lock);
}
static int status_get(char *buf,const struct kernel_param *kp)
{
 u8 gpu[4]={0},profile=0;int a,b,n;
 mutex_lock(&control_lock);a=read_gpu(gpu);b=ec_read(0x95,&profile);
 n=scnprintf(buf,PAGE_SIZE,"gpu_ret=%d gpu=%02x,%02x,%02x,%02x profile_ret=%d profile=%02x ac=%d changed=%d paused=%d thermal_hold=%d last_result=%d\n",a,gpu[0],gpu[1],gpu[2],gpu[3],b,profile,power_supply_is_system_supplied()>0,changed,paused,thermal_hold,last_result);
 mutex_unlock(&control_lock);return n;
}
static const struct kernel_param_ops status_ops={.get=status_get};
module_param_cb(status,&status_ops,NULL,0400);
static int pm_event(struct notifier_block *nb,unsigned long action,void *unused)
{
 switch(action){
 case PM_SUSPEND_PREPARE:case PM_HIBERNATION_PREPARE:case PM_RESTORE_PREPARE:
  mutex_lock(&control_lock);paused=true;mutex_unlock(&control_lock);
  cancel_delayed_work_sync(&control_work);
  mutex_lock(&control_lock);last_result=restore_flags();mutex_unlock(&control_lock);break;
 case PM_POST_SUSPEND:case PM_POST_HIBERNATION:case PM_POST_RESTORE:
  mutex_lock(&control_lock);paused=false;schedule_delayed_work(&control_work,msecs_to_jiffies(5000));mutex_unlock(&control_lock);break;
 }
 return NOTIFY_OK;
}
static struct notifier_block pm_nb={.notifier_call=pm_event};
static int reboot_event(struct notifier_block *nb,unsigned long action,void *unused)
{
 mutex_lock(&control_lock);paused=true;mutex_unlock(&control_lock);
 cancel_delayed_work_sync(&control_work);
 mutex_lock(&control_lock);last_result=restore_flags();mutex_unlock(&control_lock);return NOTIFY_DONE;
}
static struct notifier_block reboot_nb={.notifier_call=reboot_event};
static int __init ctgp_init(void)
{
 u8 design[8],zero[8]={0},gpu[4],profile;int ret;
 if(!dmi_match(DMI_SYS_VENDOR,"HP")||!dmi_match(DMI_BOARD_NAME,"8A1A"))return -ENODEV;
 ret=hp_query(0x28,zero,8,design,8);if(ret||design[3]!=1)return -EOPNOTSUPP;
 ret=read_gpu(gpu);if(ret)return ret;
 if(gpu[0]>1||gpu[1]>1||gpu[2]!=1)return -EOPNOTSUPP;
 ret=ec_read(0x95,&profile);if(ret)return ret;
 if(profile!=0x30)return -EOPNOTSUPP;
 original_flags[0]=gpu[0];original_flags[1]=gpu[1];INIT_DELAYED_WORK(&control_work,worker);
 ret=register_pm_notifier(&pm_nb);if(ret)return ret;
 ret=register_reboot_notifier(&reboot_nb);if(ret){unregister_pm_notifier(&pm_nb);return ret;}
 mutex_lock(&control_lock);initialized=true;last_result=reconcile();mutex_unlock(&control_lock);
 if(last_result){unregister_reboot_notifier(&reboot_nb);unregister_pm_notifier(&pm_nb);return last_result;}
 schedule_delayed_work(&control_work,msecs_to_jiffies(5000));
 pr_info("omen_ctgp: board-scoped controller loaded; no thermal-profile or EC writes\n");return 0;
}
static void __exit ctgp_exit(void)
{
 unregister_reboot_notifier(&reboot_nb);unregister_pm_notifier(&pm_nb);
 mutex_lock(&control_lock);paused=true;mutex_unlock(&control_lock);cancel_delayed_work_sync(&control_work);
 mutex_lock(&control_lock);restore_flags();mutex_unlock(&control_lock);
}
module_init(ctgp_init);module_exit(ctgp_exit);
MODULE_LICENSE("GPL");MODULE_VERSION("1.0");
MODULE_DESCRIPTION("HP 8A1A AC-only CTGP/PPAB policy, preserving profile and thermal protections");
