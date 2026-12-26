const $ = id => document.getElementById(id)
const feed=$('feed'), basket=$('basket'), login=$('login'), settings=$('settings')
let busy=false, stream, timer
function el(parent,tag,text='',cls=''){
  const node=document.createElement(tag)
  node.textContent=text
  node.className=cls
  parent.append(node)
  return node
}
function button(parent,title,action,{allowDuringChat=false}={}){
  const b=el(parent,'button',title)
  b.onclick=async()=>{if(!busy||allowDuringChat) await action(b)}
  return b
}
function bubble(text='',mine=false){
  const box=el(feed,'div',text,'bubble'+(mine?' mine':''))
  feed.scrollTop=feed.scrollHeight
  return box
}
function warn(msg){
  const box=document.querySelector('dialog[open]')||document.body
  box.append($('notice'))
  $('notice').textContent=msg
  clearTimeout(timer)
  timer=setTimeout(()=>$('notice').textContent='',4500)
}
window.onunhandledrejection=e=>warn(e.reason.message)
async function api(path,body,method=body?'POST':'GET'){
  const r=await fetch('/api/'+path,{method,headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
  const x=await r.json()
  if(!r.ok)throw Error(x.error|| (typeof x.detail==='string'?x.detail:'Check the entered values'))
  return x
}
function card(parent,x){
  const div=el(parent,'div','','card')
  el(div,'strong',x.name+' · ₹'+x.price)
  el(div,'p',x.restaurant+' · '+x.eta_minutes+' min · ★ '+x.rating)
  el(div,'p',x.veg_type+(x.jain_friendly?' · Jain':'')+' · Spice '+x.spice_level+'/5 · '+(x.allergens.join(', ')||'No listed allergens'))
  return div
}
async function refresh(){
  const cart=await api('cart')
  basket.replaceChildren()
  $('count').textContent=cart.items.reduce((n,x)=>n+x.quantity,0)
  async function edit(x,n,op){
    await api('cart/items',{dish_id:x.id,quantity:Math.max(n,1),operation:op,expected_cart_version:cart.version})
    await refresh()
  }
  if(!cart.items.length) el(basket,'p','Your picks will appear here. No order goes through without your approval.')
  for(const x of cart.items){
    const box=card(basket,x)
    button(box,'−',()=>edit(x,x.quantity-1,x.quantity===1?'remove':'set'))
    el(box,'strong',' '+x.quantity+' ')
    button(box,'+',()=>edit(x,x.quantity+1,'set'))
    button(box,'Remove',()=>edit(x,1,'remove'))
  }
  el(basket,'hr')
  el(basket,'strong','Total ₹'+cart.total+' / ₹'+cart.budget)
  if(cart.items.length){
    el(basket,'p',cart.eta_minutes+' min · '+cart.address)
    button(basket,'Review order',()=>send('preview')).className='primary'
  }
}
async function start(){
  const p=await api('profile')
  login.close()
  $('location').textContent=p.city+' · '+p.diet+' · '+(p.allergens.length?'Excludes '+p.allergens.join(', '):'No exclusions')
  for(const x of $('profile').elements) if(x.name) x.value=p[x.name]
  await refresh()
  const orders=await api('orders')
  if(orders.length)watch(orders[0].order_id)
}
function watch(id){
  stream?.close()
  stream=new EventSource('/api/orders/'+id+'/events')
  stream.onmessage=e=>{
    const o=JSON.parse(e.data)
    const label='₹'+o.total+' · '+o.status.replaceAll('_',' ')
    $('tracking').textContent=label
    bubble(label)
    if(['CANCELLED','DELIVERED'].includes(o.status))stream.close()
  }
}
async function send(text,approval_ref){
  if(busy||!text.trim())return
  busy=true
  $('text').value=''
  $('welcome').hidden=true
  bubble(text,true)
  const trace=el(feed,'details','','trace')
  el(trace,'summary','Genie activity')
  const box=bubble()
  let ref
  try{
    const r=await fetch('/api/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text,approval_ref})})
    if(!r.ok) throw Error('Please sign in again')
    let buffer=''
    for await(const chunk of r.body.pipeThrough(new TextDecoderStream())){
      buffer+=chunk
      const parts=buffer.split('\n\n')
      buffer=parts.pop()
      for(const s of parts){
        const {event,value}=JSON.parse(s.slice(6))
        if(event==='tool'||event==='mode')el(trace,'div',value.replaceAll('_',' '))
        if(event==='text'||event==='error')box.append(value)
        if(event==='preview')ref=value
        if(event==='order')watch(value)
        feed.scrollTop=feed.scrollHeight
      }
    }
    if(ref){
      const row=el(box,'div')
      button(row,'Yes',()=>{row.remove();return send('yes',ref)}).className='primary'
      button(row,'No',()=>{row.remove();return send('no')})
    }
    await refresh()
    feed.scrollTop=feed.scrollHeight
  }finally{busy=false}
}
$('ask').onsubmit=e=>{e.preventDefault();send($('text').value)}
document.querySelectorAll('.suggestions button').forEach(b=>b.onclick=()=>send(b.textContent))
$('home').onclick=()=>$('text').focus()
$('explore').onclick=async()=>{
  $('welcome').hidden=true
  const box=bubble('Nearby picks')
  for(const x of (await api('restaurants?limit=12')).matches){
    button(card(box,x),'Add to cart',async()=>{await api('cart/items',{dish_id:x.id});await refresh();warn('Basket updated')})
  }
  box.scrollIntoView()
}
$('orders').onclick=async()=>{
  const orders=await api('orders')
  const box=bubble(orders.length?'Recent orders':'No orders yet.')
  for(const o of orders){
    const line=el(box,'p',o.cart.items.map(x=>x.name).join(', ')+' · ₹'+o.total+' · '+o.status)
    if(['PLACED','ACCEPTED'].includes(o.status))button(line,'Cancel order',async b=>{
      await api('orders/'+o.order_id+'/cancel',{});b.textContent='Cancelled';b.disabled=true
    },{allowDuringChat:true})
  }
  box.scrollIntoView()
}
$('prefs').onclick=()=>settings.showModal()
$('profile').onsubmit=async e=>{
  e.preventDefault()
  const v=Object.fromEntries(new FormData(e.target))
  v.allergens=v.allergens.split(',').map(s=>s.trim()).filter(Boolean)
  v.budget=Number(v.budget)
  await api('profile',v,'PATCH')
  settings.close()
  await start()
}
$('account').onsubmit=async e=>{
  e.preventDefault()
  await api('auth/'+e.submitter.value,Object.fromEntries(new FormData(e.target)))
  await start()
}
$('token').onclick=async()=>$('secret').textContent=(await api('tokens',{})).token
$('revoke').onclick=async()=>{await api('tokens',undefined,'DELETE');$('secret').textContent='Other sessions revoked'}
$('logout').onclick=async()=>{await api('auth/logout',{});location.reload()}
$('demo').onclick=async()=>{
  const id=crypto.randomUUID()
  await api('auth/signup',{email:id+'@demo.invalid',password:crypto.randomUUID()})
  await start()
}
const Voice=window.SpeechRecognition||window.webkitSpeechRecognition
if(!Voice)$('voice').hidden=true
else $('voice').onclick=()=>{
  const recognition=new Voice()
  recognition.lang='en-IN'
  recognition.onresult=e=>$('text').value=e.results[0][0].transcript
  recognition.start()
}
login.oncancel=e=>e.preventDefault()
start().catch(()=>login.showModal())
if('speechSynthesis' in window){
  const speak=button($('ask'),'Read',()=>{
    speechSynthesis.cancel()
    const last=[...feed.querySelectorAll('.bubble:not(.mine)')].pop()
    if(last)speechSynthesis.speak(new SpeechSynthesisUtterance(last.innerText))
  })
  speak.type='button'
}
