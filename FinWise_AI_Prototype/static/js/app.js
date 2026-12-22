function toggleScenarioFields(){
  const type=document.getElementById('costType');
  if(!type) return;
  const one=type.value==='one-time';
  document.getElementById('frequencyField').classList.toggle('hidden-field',one);
  document.getElementById('durationField').classList.toggle('hidden-field',!one);
}
document.addEventListener('DOMContentLoaded',()=>{
  toggleScenarioFields();
  document.querySelectorAll('input[type="date"]').forEach(el=>{if(!el.value) el.value=new Date().toISOString().slice(0,10)});
  document.querySelectorAll('.flash').forEach(el=>{setTimeout(()=>{if(el.isConnected)el.classList.add('fade')},5000)});
});
