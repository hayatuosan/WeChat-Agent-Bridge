import { spawn } from "node:child_process"
import { homedir } from "node:os"
import { join } from "node:path"
export const WeChatAlerts = async ({directory,client}) => {
 const pending=new Map()
 function run(file,mode,x) {
  const child=spawn(process.env.WECHAT_AGENT_PYTHON || "python.exe",
    ["-I",join(homedir(),".codex/wechat-notify",file),mode],{windowsHide:true,stdio:["pipe","pipe","ignore"]})
  child.on("error",()=>{})
  child.stdin.on("error",()=>{})
  child.stdin.end(JSON.stringify(x))
  return child
 }
 return {event:async ({event})=>{
  const p=event.properties
  if(event.type==="permission.replied"){
   const key=p.requestID||p.permissionID
   const proc=pending.get(key)
   pending.delete(key)
   if(proc)proc.kill()
   return
  }
  if(event.type==="question.asked"){
   run("observer.py","open",{directory,id:p.id,sid:p.sessionID,question:p.questions?.map(q=>q.question).join("\n")})
   return
  }
  if(!["permission.asked","permission.updated"].includes(event.type)||!p?.id||!p.sessionID||pending.has(p.id))return
  const child=run("approval.py","open",{directory,id:p.id,sid:p.sessionID,tool:p.permission||p.type,input:{patterns:p.patterns||p.pattern,metadata:p.metadata}})
  pending.set(p.id,child)
  let buf=""
  child.stdout.on("data",chunk=>buf+=chunk)
  child.on("close",async status=>{
   if(pending.get(p.id)!==child)return
   pending.delete(p.id)
   if(status!==0||!buf.trim())return
   let result
   try{
    const {response,code}=JSON.parse(buf)
    if(!["once","reject"].includes(response)||!/^[A-F0-9]{8}$/.test(code))return
    const res=await client.postSessionIdPermissionsPermissionId({path:{id:p.sessionID,permissionID:p.id},query:{directory},body:{response}})
    result=!res.error&&res.data===true?code+" OpenCode 已接收"+(response==="once"?"单次同意":"拒绝"):code+" OpenCode 未确认，请在电脑检查。"
   }catch{result="OpenCode 权限回复未确认，请在电脑检查。"}
   run("observer.py","open",{directory,sid:p.sessionID,id:p.id+"-reply",question:result})
  })
 }}
}
