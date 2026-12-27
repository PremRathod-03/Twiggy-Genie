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
  b.onclick=async()=>{
    if(busy&&!allowDuringChat)return
    b.disabled=true
    try{await action(b)}catch(err){warn(err.message)}finally{b.disabled=false}
  }
  return b
}
function bubble(text='',mine=false){
  const box=el(feed,'div',text,'bubble'+(mine?' mine':''))
  feed.scrollTop=feed.scrollHeight
  return box
}
function warn(msg){
  if(!msg||/fetch|load failed|network|JSON|unexpected|undefined|timeout|^[A-Z_]+$/i.test(msg))
    msg='Connection interrupted. Check your basket and Orders before retrying.'
  const box=document.querySelector('dialog[open]')||document.body
  box.append($('notice'))
  $('notice').textContent=msg
  clearTimeout(timer)
  timer=setTimeout(()=>$('notice').textContent='',4500)
}
window.onunhandledrejection=e=>warn(e.reason.message)
function handleForm(form,submit){
  let saving=false
  form.onsubmit=async e=>{
    e.preventDefault()
    if(saving)return
    saving=true
    try{await submit(e)}catch(err){warn(err.message)}finally{saving=false}
  }
}
async function api(path,body,method=body?'POST':'GET'){
  const r=await fetch('/api/'+path,{method,headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
  const x=await r.json()
  if(r.status===401 && !path.startsWith('auth/')&&!login.open&&$('location').textContent) location.reload()
  if(!r.ok)throw Error(reasons[x.error]||(typeof x.detail==='string'?x.detail:r.status===422?'Check your details and listed allergens.':r.status===429?'Too many attempts. Try again in a minute.':'Could not update. Check your basket and retry.'))
  return x
}
function card(parent,x){
  const div=el(parent,'div','','card')
  el(div,'strong',x.name+' · ₹'+x.price)
  el(div,'p',x.restaurant+' · '+x.eta_minutes+' min · ★ '+x.rating)
  el(div,'p',x.veg_type+(x.jain_friendly?' · Jain':'')+' · Spice '+x.spice_level+'/5 · '+(x.allergens.join(', ')||'No listed allergens'))
  return div
}
async function refresh(snapshot){
  const next=snapshot||await api('cart')
  if(cart&&next.version<cart.version)return
  cart=next
  basket.replaceChildren()
  $('count').textContent=cart.items.reduce((n,x)=>n+x.quantity,0)
  if(cart.items.length)el(basket,'strong',cart.items[0].restaurant)
  if(!cart.items.length) el(basket,'p','Your picks will appear here. No order goes through without your approval.')
  for(const x of cart.items){
    const box=card(basket,x)
    el(box,'p','Subtotal ₹'+x.line_total)
    controls(box,x)
  }
  el(basket,'hr')
  el(basket,'strong','Total ₹'+cart.total+' / ₹'+cart.budget+' · ₹'+cart.remaining+' left')
  if(cart.items.length){
    el(basket,'p',cart.eta_minutes+' min · '+cart.address)
    button(basket,'Clear basket',()=>{if(confirm('Remove every dish?'))return change(cart.items[0],'clear')})
    button(basket,'Review order',()=>{go('home');return send('preview')}).className='primary'
  }
  if(!browse.hidden)await loadExplore()
}
async function start(){
  cart=null
  const p=await api('profile')
  login.close()
  $('email').textContent=p.email?.endsWith('@demo.invalid')?'Demo account':p.email
  $('account').reset()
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
    if($('tracking').dataset.event!==id+o.status)bubble(label)
    $('tracking').dataset.event=id+o.status
    if(!historyView.hidden)showOrders().catch(err=>warn(err.message))
    if(['CANCELLED','DELIVERED'].includes(o.status))stream.close()
  }
}
async function send(text,approval_ref){
  if(busy||!text.trim())return
  busy=true
  $('ask').setAttribute('aria-busy','true')
  $('ask').querySelector('.primary').disabled=true
  $('text').value=''
  $('welcome').hidden=true
  bubble(text,true)
  const trace=el(feed,'details','','trace')
  el(trace,'summary','Genie activity')
  const box=bubble()
  let ref
  try{
    const r=await fetch('/api/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text,approval_ref})})
    if(r.status===401) return location.reload()
    if(!r.ok) throw Error('Please try again in a minute.')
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
    if(!box.textContent.trim())throw Error('Interrupted')
    if(ref){
      const row=el(box,'div','','approval')
      button(row,'Yes',()=>{row.remove();return send('yes',ref)}).className='primary'
      button(row,'No',()=>{row.remove();return send('no',ref)})
    }
    await refresh()
    feed.scrollTop=feed.scrollHeight
  }catch(err){
    box.textContent='Connection interrupted. Review your basket and orders before retrying.'
    await refresh()
  }finally{
    busy=false
    $('ask').removeAttribute('aria-busy')
    $('ask').querySelector('.primary').disabled=false
  }
}
$('ask').onsubmit=e=>{e.preventDefault();send($('text').value)}
document.querySelectorAll('.suggestions button').forEach(b=>b.onclick=()=>send(b.textContent))
let cart, menuId, catalogue, loadNumber=0
const browse=$('browse'), results=$('results'), historyView=$('history')
const reasons={
  RESTAURANT_CLOSED:'Closed now', DIET_CONFLICT:'Outside your diet',
  ALLERGEN_CONFLICT:'Contains an excluded allergen', ETA_EXCEEDED:'Outside your time limit',
  BUDGET_EXCEEDED:'Over your budget', MIXED_RESTAURANT_CART:'Choose a single restaurant',
  STALE_CART:'Your basket changed. Review it and try again.',
  CANCELLATION_NOT_ALLOWED:'Preparation has started. You can still track this order.',
  PROFILE_CONFLICT:'These preferences conflict with the basket.',
  INVALID_QUANTITY:'Choose between 1 and 50 portions.'
}
function navigate(view){
  feed.hidden=view!=='home'
  $('ask').hidden=feed.hidden
  browse.hidden=view!=='explore'
  historyView.hidden=view!=='orders'
  for(const id of ['home','explore','orders']) $(id).setAttribute('aria-current',id===view?'page':'false')
  if(view==='home') $('text').focus()
  if(view==='explore') loadExplore().catch(e=>warn(e.message))
  if(view==='orders') showOrders().catch(e=>warn(e.message))
}
function go(view){
  if(location.hash!=='#'+view) history.pushState(null,'','#'+view)
  navigate(view)
}
window.onpopstate=()=>navigate(['orders','explore'].includes(location.hash.slice(1))?location.hash.slice(1):'home')
for(const id of ['home','explore','orders']) $(id).onclick=()=>go(id)

async function change(x,operation='add',quantity=1,version=cart.version){
  const first=cart.items[0]
  if(operation==='add' && first && first.restaurant_id!==x.restaurant_id){
    $('decision').textContent='Replace your basket from '+first.restaurant+' with '+x.name+' (₹'+x.price+') from '+x.restaurant+'?'
    $('keep').onclick=()=>$('switch').close()
    $('current').onclick=()=>{
      $('switch').close()
      HTMLFormElement.prototype.reset.call($('filters'))
      menuId=first.restaurant_id
      go('explore')
    }
    $('replace').onclick=async()=>{
      $('switch').close()
      await change(x,'switch',1,version)
    }
    $('switch').showModal()
    return
  }
  const current=cart.items.find(y=>y.id===x.id)
  const cost=x.price*(operation==='add'?quantity:operation==='set'?quantity-current.quantity:0)
  if(cost>cart.remaining){
    warn('₹'+cart.total+' + ₹'+cost+' is ₹'+(cost-cart.remaining)+' over ₹'+cart.budget+'. Basket unchanged. Choose up to ₹'+cart.remaining+'.')
    return
  }
  try{
    await api('cart/items',{dish_id:x.id,quantity,operation,expected_cart_version:version})
    document.querySelectorAll('.approval').forEach(row=>row.remove())
    await refresh()
    if(operation==='add'||operation==='switch') warn('Added '+x.name)
  }catch(err){
    await refresh()
    warn(err.message)
  }
}
function controls(box,x){
  const line=cart.items.find(y=>y.id===x.id)
  const version=cart.version
  if(!line){
    button(box,'Add to basket',()=>change(x,'add',1,version)).className='primary'
    return
  }
  button(box,'−',()=>change(line,line.quantity===1?'remove':'set',Math.max(1,line.quantity-1),version)).ariaLabel='Decrease '+x.name
  el(box,'strong',' '+line.quantity+' ')
  button(box,'+',()=>change(line,'set',line.quantity+1,version)).ariaLabel='Increase '+x.name
  button(box,'Remove',()=>change(line,'remove',1,version))
}
async function loadExplore(){
  const ticket=++loadNumber
  results.textContent='Finding restaurants…'
  const data=await api('restaurants?limit=500')
  if(ticket!==loadNumber)return
  catalogue=data
  const cuisine=$('cuisine'), selected=cuisine.value
  cuisine.replaceChildren(new Option('All cuisines',''))
  for(const value of [...new Set(data.restaurants.map(r=>r.cuisine))].sort()) cuisine.add(new Option(value,value))
  cuisine.value=selected
  await renderBrowse()
}
async function renderBrowse(){
  if(!catalogue)return
  const ticket=++loadNumber
  const term=$('search').value.trim().toLowerCase()
  const matches=x=>!term||[x.name,x.restaurant,x.id].some(v=>v.toLowerCase().includes(term))
  const fits=x=>x.price<=Number($('price').value||Infinity)&&x.eta_minutes<=Number($('eta').value||Infinity)&&(!$('veg').checked||x.veg_type==='veg')
  results.replaceChildren()
  if(menuId){
    const menu=await api('restaurants/'+menuId+'/menu')
    if(ticket!==loadNumber)return
    const nav=el(results,'div','','menuNav')
    button(nav,'← Restaurants',()=>{menuId=null;renderBrowse();browse.scrollTop=0})
    const find=el(nav,'input')
    find.type='search'
    find.placeholder='Search this menu'
    find.setAttribute('aria-label',find.placeholder)
    const count=el(nav,'small')
    count.setAttribute('role','status')
    find.oninput=()=>{
      let n=0
      for(const box of results.querySelectorAll('.card')){
        box.hidden=!box.querySelector('strong').textContent.toLowerCase().includes(find.value.trim().toLowerCase())
        if(!box.hidden)n++
      }
      count.textContent=n+' found'
      browse.scrollTop=0
    }
    el(results,'h2',menu.restaurant.name+' · '+menu.restaurant.cuisine)
    const dishes=menu.dishes.filter(x=>matches(x)&&fits(x))
    if(!dishes.length) el(results,'p','No dishes match. Clear filters to see the full menu.')
    for(const x of dishes){
      const box=card(results,x)
      box.dataset.dish=x.id
      if(!x.eligible||x.price>cart.budget) el(box,'small',reasons[x.reason]||'Over budget')
      else controls(box,x)
    }
    return
  }
  for(const r of catalogue.restaurants){
    const rows=catalogue.matches.filter(x=>x.restaurant_id===r.id&&matches(x)&&fits(x))
    if(!rows.length||r.rating<Number($('rating').value)||($('cuisine').value&&r.cuisine!==$('cuisine').value))continue
    const box=el(results,'article','','merchant')
    box.dataset.restaurant=r.id
    el(box,'strong',r.name)
    el(box,'p',r.cuisine+' · ★ '+r.rating+' · Open')
    el(box,'p',rows[0].eta_minutes+' min and up · From ₹'+Math.min(...rows.map(x=>x.price)))
    if(cart.items[0]?.restaurant_id===r.id)el(box,'small','Current basket · ')
    button(box,'View menu',()=>{menuId=r.id;return renderBrowse()})
  }
  if(!results.children.length) el(results,'p','No matching open restaurants. Clear filters or review Preferences.')
}
$('filters').onsubmit=e=>e.preventDefault()
$('filters').oninput=()=>{menuId=null;renderBrowse()}
$('reset').onclick=()=>{HTMLFormElement.prototype.reset.call($('filters'));menuId=null;renderBrowse()}
let orderTicket=0,historyKey=''
async function showOrders(){
  const ticket=++orderTicket
  const orders=await api('orders')
  const key=JSON.stringify(orders.map(o=>[o.order_id,o.status]))
  if(ticket!==orderTicket||key===historyKey)return
  historyKey=key
  historyView.replaceChildren()
  el(historyView,'h2',orders.length?'Recent orders':'No orders yet')
  for(const o of orders){
    const line=el(historyView,'article','','merchant')
    el(line,'strong',o.cart.items[0].restaurant+' · ₹'+o.total)
    el(line,'p',o.cart.items.map(x=>x.quantity+' × '+x.name).join(', '))
    el(line,'p',o.events.map(e=>e.status.replaceAll('_',' ')+' '+new Date(e.at*1000).toLocaleTimeString()).join(' → '))
    if(['PLACED','ACCEPTED'].includes(o.status))button(line,'Cancel order',async()=>{
      await api('orders/'+o.order_id+'/cancel',{})
      await showOrders()
    },{allowDuringChat:true})
  }
}

$('jump').onclick=()=>$('cart').focus()
let syncing=false,offline=false
async function syncViews(){
  if(syncing||busy||document.hidden||login.open||!cart)return
  syncing=true
  try{
    const next=await api('cart')
    if(!busy&&next.version>cart.version){
      document.querySelectorAll('.approval').forEach(row=>row.remove())
      await refresh(next)
      warn('Basket updated elsewhere. Review the latest quantities.')
    }
    if(!historyView.hidden)await showOrders()
    offline=false
  }catch{
    if(!offline)warn('Connection interrupted. Reconnecting automatically.')
    offline=true
  }finally{syncing=false}
}
setInterval(syncViews,4000)
window.addEventListener('focus',syncViews)
window.addEventListener('online',syncViews)
document.addEventListener('visibilitychange',syncViews)
settings.onclose=()=>{$('secret').textContent=''}
$('prefs').onclick=()=>settings.showModal()
handleForm($('profile'),async e=>{
  const v=Object.fromEntries(new FormData(e.target))
  v.allergens=v.allergens.split(',').map(s=>s.trim()).filter(Boolean)
  v.budget=Number(v.budget)
  try{await api('profile',v,'PATCH')}
  catch(err){
    if(err.message!==reasons.PROFILE_CONFLICT)return warn(err.message)
    if(!confirm('Your current dishes conflict with these preferences. Clear the basket and save?'))return
    await api('profile?clear_version='+cart.version,v,'PATCH')
  }
  menuId=null
  settings.close()
  await start()
})
handleForm($('account'),async e=>{
  await api('auth/'+e.submitter.value,Object.fromEntries(new FormData(e.target)))
  await start()
})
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
let listening
if(Voice)$('voice').onclick=()=>{
  if(listening){listening.stop();return}
  window.speechSynthesis?.cancel()
  const recognition=new Voice()
  recognition.lang='en-IN'
  recognition.onresult=e=>{
    $('text').value=e.results[0][0].transcript.slice(0,800)
    $('text').focus()
    warn('Review your words before sending.')
  }
  recognition.onend=()=>{
    listening=null
    $('voice').textContent='Mic'
    $('voice').setAttribute('aria-pressed','false')
  }
  recognition.onerror=()=>warn('Voice input unavailable. Type your message instead.')
  recognition.start()
  listening=recognition
  $('voice').textContent='Listening · Stop'
  $('voice').setAttribute('aria-pressed','true')
}
login.oncancel=e=>e.preventDefault()
start().then(()=>window.onpopstate()).catch(()=>login.showModal())
if('speechSynthesis' in window){
  const speak=button($('ask'),'Read',()=>{
    if(speechSynthesis.speaking||speechSynthesis.pending){speechSynthesis.cancel();speak.textContent='Read';return}
    const last=[...feed.querySelectorAll('.bubble:not(.mine)')].pop()
    if(!last||listening)return
    const utterance=new SpeechSynthesisUtterance(last.innerText)
    utterance.onend=()=>speak.textContent='Read'
    utterance.onerror=()=>{utterance.onend();warn('Speech unavailable. Read the reply in chat.')}
    speak.textContent='Stop reading'
    speechSynthesis.speak(utterance)
  })
  speak.type='button'
}
