// Optional Vosk assets are prepared by setup_voice.py. Microphone samples stay in this tab.
const mic = document.getElementById('voice')
const input = document.getElementById('text')
let modelPromise
function loadSpeechModel(){
  if(!modelPromise){
    modelPromise=new Promise((resolve,reject)=>{
      if(window.Vosk)return resolve(window.Vosk)
      const script=document.createElement('script')
      script.src='/voice/vosk.js'
      script.onload=()=>resolve(window.Vosk)
      script.onerror=reject
      document.head.append(script)
    }).then(vosk=>new Promise((resolve,reject)=>{
      const model=new vosk.Model(new URL('/voice/en-in.tar.gz',location.href).href,-1)
      const fail=()=>{clearTimeout(deadline);model.terminate();reject(new Error('Speech model unavailable'))}
      const deadline=setTimeout(fail,30000)
      model.on('load',event=>{
        if(!event.result)return fail()
        clearTimeout(deadline)
        resolve(model)
      })
    }))
      .catch(error=>{modelPromise=null;throw error})
  }
  return modelPromise
}

let stopListening
async function dictate(){
  if(stopListening)return stopListening()
  if(busy)return
  window.speechSynthesis?.cancel()
  mic.disabled=true
  mic.textContent='Loading…'
  const original=input.value
  let context,stream,processor,recognizer,timer,ending=false
  let finalText='',partial=''
  function cleanup(){
    clearTimeout(timer)
    processor?.disconnect()
    stream?.getTracks().forEach(track=>track.stop())
    context?.close()
    context=null
    stopListening=null
    window.removeEventListener('pagehide',stop)
  }
  function reset(){
    mic.disabled=false
    mic.textContent='Mic'
    mic.setAttribute('aria-pressed','false')
  }
  function stop(){
    if(ending)return
    ending=true
    cleanup()
    mic.disabled=true
    mic.textContent='Finishing…'
    recognizer.retrieveFinalResult()
    setTimeout(finish,1000)
  }
  function finish(){
    if(!recognizer)return
    recognizer.remove()
    recognizer=null
    reset()
    const words=(finalText.trim()||partial).trim()
    if(input.value!==original)return
    if(words)input.value=words.slice(0,800)
    input.focus()
    warn(words?'Review the transcript before sending.':'No clear speech detected. Tap Mic and try again.')
  }
  try{
    context=new AudioContext({sampleRate:16000})
    await context.resume()
    const model=await loadSpeechModel()
    mic.textContent='Allow mic…'
    stream=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true}})
    recognizer=new model.KaldiRecognizer(context.sampleRate)
    recognizer.on('partialresult',m=>{partial=m.result.partial})
    recognizer.on('result',m=>{
      if(m.result.text)finalText+=' '+m.result.text
      if(ending)finish()
      else if(finalText.trim())stop()
    })
    processor=context.createScriptProcessor(4096,1,1)
    processor.onaudioprocess=e=>{if(!ending)recognizer.acceptWaveform(e.inputBuffer)}
    context.createMediaStreamSource(stream).connect(processor)
    processor.connect(context.destination)
    stopListening=stop
    mic.disabled=false
    mic.textContent='Listening · Stop'
    mic.setAttribute('aria-pressed','true')
    window.addEventListener('pagehide',stop)
    timer=setTimeout(stop,15000)
  }catch(error){
    cleanup()
    recognizer?.remove()
    reset()
    warn(error.name==='NotAllowedError'?'Allow microphone access in browser and system settings.':
         error.name==='NotFoundError'?'No input device found. Check your microphone.':
         'Local dictation could not start. Refresh this tab and try again.')
  }
}

if(window.isSecureContext && navigator.mediaDevices?.getUserMedia && window.AudioContext){
  fetch('/voice/vosk.js',{method:'HEAD'}).then(response=>{
    if(!response.ok||!response.headers.get('content-type')?.includes('javascript'))return
    mic.hidden=false
    mic.title='On-device English dictation. Tap again to stop.'
    mic.onclick=dictate
  }).catch(()=>{})
}
