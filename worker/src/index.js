const MODEL = "@cf/meta/llama-3.2-3b-instruct";
const ALLOWED_ORIGIN = "https://ghxst-workspace.onrender.com";
function response(data, status=200, origin=ALLOWED_ORIGIN) {
  return new Response(JSON.stringify(data), {status, headers:{
    "content-type":"application/json; charset=utf-8",
    "access-control-allow-origin": origin,
    "access-control-allow-methods":"GET,POST,OPTIONS",
    "access-control-allow-headers":"Content-Type",
    "vary":"Origin"
  }});
}
function corsOrigin(request) {
  const origin=request.headers.get("Origin")||"";
  return origin===ALLOWED_ORIGIN ? origin : "null";
}
async function infer(env, messages, max_tokens=700) {
  const result=await env.AI.run(MODEL,{messages,max_tokens,temperature:0.65});
  return result.response || result.output_text || "";
}
export default {
 async fetch(request,env) {
  const origin=corsOrigin(request);
  const url=new URL(request.url);
  if(request.method==="OPTIONS") return new Response(null,{status:204,headers:{
    "access-control-allow-origin":origin,"access-control-allow-methods":"GET,POST,OPTIONS",
    "access-control-allow-headers":"Content-Type","access-control-max-age":"86400","vary":"Origin"
  }});
  if(origin==="null") return response({error:"Origin not allowed"},403,origin);
  if(url.pathname==="/health"||url.pathname==="/api/status") return response({
    app:"GHXST",status:"ok",model:MODEL,model_ready:true,provider:"Cloudflare Workers AI",
    free_tier:"Usage-limited; daily free allocation applies"
  },200,origin);
  if(url.pathname==="/api/chat"&&request.method==="POST") {
    let body;try{body=await request.json()}catch{return response({detail:"Invalid JSON"},400,origin)}
    const message=String(body.message||"").trim();
    if(!message)return response({detail:"Message cannot be empty"},400,origin);
    if(message.length>10000)return response({detail:"Message too long"},413,origin);
    const history=Array.isArray(body.history)?body.history.slice(-12):[];
    const messages=[{role:"system",content:"You are GHXST, a helpful, direct, capable AI assistant. Be accurate, explain uncertainty, and never claim actions you did not perform. For current facts, say when live verification is needed."},
      ...history.filter(m=>m&&["user","assistant"].includes(m.role)&&typeof m.content==="string").map(m=>({role:m.role,content:m.content.slice(0,6000)})),
      {role:"user",content:message}];
    try {const reply=await infer(env,messages,800);return response({reply,model:MODEL},200,origin)}
    catch(e){return response({detail:"Inference unavailable: "+String(e.message||e).slice(0,240)},503,origin)}
  }
  if(url.pathname==="/api/learn"&&request.method==="POST") {
    let body;try{body=await request.json()}catch{return response({detail:"Invalid JSON"},400,origin)}
    const topic=String(body.topic||"").trim();if(!topic)return response({detail:"A topic is required"},400,origin);
    try {
      const teacher=await infer(env,[{role:"user",content:"Teach the following topic accurately and concisely. Flag uncertainty: "+topic}],500);
      const critique=await infer(env,[{role:"user",content:"Critique this lesson for factual errors and omissions. Be strict: "+teacher}],400);
      const lesson=await infer(env,[{role:"user",content:"Revise into a concise reliable reference note using this critique. Do not invent facts. Lesson: "+teacher+" Critique: "+critique}],400);
      return response({topic,lesson,critique,note:"This is a reviewed learning note, not model-weight training."},200,origin);
    }catch(e){return response({detail:"Learning cycle unavailable: "+String(e.message||e).slice(0,200)},503,origin)}
  }
  return response({detail:"Not found"},404,origin);
 }
};