'use strict';
const $ = id => document.getElementById(id);
let stops = [], initial = [], bounds, result = null, version = 0, solving = false, adding = false;
const map = L.map('map', {scrollWheelZoom: false}).setView([51.498, 0.130], 14);
L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
  maxZoom: 19,
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">OpenStreetMap</a> contributors'
}).on('tileerror', () => {$('tile-warning').hidden = false;}).addTo(map);
const markers = L.layerGroup().addTo(map), routeLayer = L.layerGroup().addTo(map), accessLayer = L.layerGroup().addTo(map);
const baselineLayer = L.layerGroup().addTo(map);
const clone = value => JSON.parse(JSON.stringify(value));
const latlng = point => [point[1], point[0]];
const time = seconds => `${(seconds/60).toFixed(1)} min`;
const km = meters => `${(meters/1000).toFixed(2)} km`;
const nameFor = index => index === 0 ? 'D' : String(index);
const inBounds = point => bounds && point[0]>=bounds[0] && point[0]<=bounds[2] && point[1]>=bounds[1] && point[1]<=bounds[3];
function message(text, error=false) {$('status').textContent=text;$('status').classList.toggle('error',error);}
function node(tag, className, text) {const element=document.createElement(tag);if(className)element.className=className;if(text!==undefined)element.textContent=text;return element;}
function updateButtons() {
  $('optimize').disabled = solving || stops.length<2;
  $('optimize').textContent = solving ? 'Calculating road routes…' : 'Optimize driving route ↗';
  $('lookup').disabled = adding || stops.length>=12;
  $('add-coordinates').disabled = stops.length>=12;
  $('clear').disabled = stops.length<=1;
}
function invalidate(text='Stops changed. Press Optimize driving route to recalculate.') {
  ++version; result=null;solving=false;
  routeLayer.clearLayers();baselineLayer.clearLayers();accessLayer.clearLayers();
  $('results').hidden=true;$('warnings').replaceChildren();$('live').textContent='Needs optimization';
  message(text);updateButtons();
}
function fitStops() {if(stops.length)map.fitBounds(L.latLngBounds(stops.map(s=>latlng(s.location))),{padding:[45,45],maxZoom:15});}
function renderStops() {
  markers.clearLayers();$('stops').replaceChildren();
  $('counter').textContent=`${Math.max(0,stops.length-1)} / 11`;
  $('stop-count').textContent=` / ${Math.max(0,stops.length-1)} deliveries`;
  stops.forEach((stop,i)=>{
    const icon=L.divIcon({className:'map-pin',html:`<div class="pin-body${i===0?' depot':''}">${nameFor(i)}</div>`,iconSize:[30,30],iconAnchor:[15,15]});
    const marker=L.marker(latlng(stop.location),{icon,draggable:true,title:`${nameFor(i)}: ${stop.name}`,alt:`${nameFor(i)}: ${stop.name}`}).addTo(markers);
    marker.bindTooltip(node('span','',`${nameFor(i)} · ${stop.name}`));
    marker.on('dragstart',()=>invalidate('Moving a stop. Optimize again when ready.'));
    marker.on('dragend',()=>{
      const p=marker.getLatLng(),point=[p.lng,p.lat];
      if(!inBounds(point))message('Keep stops in the Belvedere / Thamesmead / Abbey Wood demo area.',true);
      else stop.location=point;
      renderStops();
    });
    const item=node('li','stop'+(i===0?' depot':''));item.dataset.index=i;
    const badge=node('span','step-badge',nameFor(i));
    const info=node('div','stop-info');info.append(node('b','',stop.name),node('small','',`${stop.location[1].toFixed(5)}, ${stop.location[0].toFixed(5)}`));
    const actions=node('div','stop-actions');
    const locate=node('button','','Locate');locate.type='button';locate.setAttribute('aria-label',`Locate ${stop.name}`);locate.onclick=()=>{map.setView(latlng(stop.location),17);marker.openTooltip();};actions.append(locate);
    if(i){
      const depot=node('button','','Set as depot');depot.type='button';depot.setAttribute('aria-label',`Make ${stop.name} the depot`);depot.onclick=()=>{[stops[0],stops[i]]=[stops[i],stops[0]];invalidate();renderStops();};
      const remove=node('button','','Remove');remove.type='button';remove.setAttribute('aria-label',`Remove ${stop.name}`);remove.onclick=()=>{stops.splice(i,1);invalidate();renderStops();};actions.append(depot,remove);
    }
    info.append(actions);item.append(badge,info);$('stops').append(item);
  });
  updateButtons();
}
function addStop(stop) {
  if(stops.length>=12){$('form-status').textContent='Maximum of 11 deliveries reached. Remove a stop first.';return false;}
  if(!inBounds(stop.location)){$('form-status').textContent='That location is outside this local demo area.';return false;}
  stops.push(stop);invalidate();renderStops();$('form-status').textContent='Stop added. Check the pin, then optimize.';return true;
}
map.on('click',event=>{
  addStop({name:$('stop-name').value.trim()||`Delivery ${stops.length}`,location:[event.latlng.lng,event.latlng.lat]});
});
function navigationURL(from,to) {
  const params=new URLSearchParams({api:'1',origin:latlng(from).join(','),destination:latlng(to).join(','),travelmode:'driving'});
  return 'https://www.google.com/maps/dir/?'+params;
}
function serviceMinutes() {return Math.max(0,Math.min(120,Number($('service-time').value)||0));}
function renderResults() {
  if(!result)return;
  $('results').hidden=false;$('duration').textContent=time(result.duration_seconds);$('distance').textContent=km(result.distance_meters)+' driving';
  const saved=result.baseline_duration_seconds-result.duration_seconds;
  $('saving').textContent=saved>=0 ? `${(saved/60).toFixed(1)} min` : `+${(-saved/60).toFixed(1)} min`;
  $('before').textContent=`vs ${time(result.baseline_duration_seconds)} input order (${result.saved_percent.toFixed(1)}%)`;
  const service=serviceMinutes();
  $('working-time').textContent=time(result.duration_seconds+(stops.length-1)*service*60);
  $('service-summary').textContent=`${stops.length-1} deliveries × ${service} min each`;
  $('results-title').textContent=$('return-depot').checked?'Your optimized round':'Your optimized one-way run';
  $('warnings').replaceChildren(...result.warnings.map(text=>node('li','',text)));
  $('itinerary').replaceChildren();
  const first=node('li');first.append(node('span','step-badge','D'));
  const firstInfo=node('div','step-content');firstInfo.append(node('b','',stops[0].name),node('small','','Start here · elapsed 0 min'));first.append(firstInfo);$('itinerary').append(first);
  let elapsed=0;
  result.legs.forEach(leg=>{
    elapsed+=leg.duration_seconds;
    const item=node('li');item.append(node('span','step-badge',nameFor(leg.to)));
    const content=node('div','step-content');content.append(node('b','',stops[leg.to].name),node('small','',`${time(leg.duration_seconds)} drive · ${km(leg.distance_meters)} · arrive +${time(elapsed)}${leg.to===0?' · return to depot':` · ${service} min delivery`}`));
    const link=node('a','navigation','Navigate ↗');link.href=navigationURL(result.snapped[leg.from].location,result.snapped[leg.to].location);link.target='_blank';link.rel='noopener noreferrer';link.setAttribute('aria-label',`Navigate from ${stops[leg.from].name} to ${stops[leg.to].name} in Google Maps`);
    item.append(content,link);$('itinerary').append(item);
    if(leg.to!==0)elapsed+=service*60;
  });
}
async function optimize() {
  if(stops.length<2)return;
  invalidate('Fetching road travel times, optimizing the order and drawing the driving route…');
  const ticket=++version;solving=true;updateButtons();$('live').textContent='Routing';
  try {
    const response=await fetch('/api/plan',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({stops,return_to_depot:$('return-depot').checked}),signal:AbortSignal.timeout(90000)});
    const data=await response.json();if(ticket!==version)return;
    if(!response.ok)throw new Error(data.error||'Could not calculate a driving route.');
    result=data;
    L.geoJSON(data.geometry,{style:{color:'#087f62',weight:5,opacity:.9}}).addTo(routeLayer);
    L.geoJSON(data.baseline_geometry,{style:{color:'#697e90',weight:4,opacity:.65,dashArray:'7 9'}}).addTo(baselineLayer);
    if(!$('show-baseline').checked)map.removeLayer(baselineLayer);
    // Keep the optimal road line above the dashed comparison.
    routeLayer.eachLayer(layer=>layer.bringToFront());
    data.snapped.forEach((point,i)=>{
      if(point.distance>5){
        L.polyline([latlng(stops[i].location),latlng(point.location)],{color:'#c07831',weight:2,dashArray:'2 5',interactive:false}).addTo(accessLayer);
        L.circleMarker(latlng(point.location),{radius:3,color:'#c07831',weight:1,fillOpacity:1}).bindTooltip(node('span','',`Road access: ${point.name||'unnamed road'} · ${Math.round(point.distance)} m snap`)).addTo(accessLayer);
      }
    });
    renderResults();$('live').textContent='Road route ready';
    message(`Optimized using estimated driving time. ${data.states.toLocaleString()} DP states, ${data.elapsed_ms.toFixed(1)} ms optimizer time (excludes routing requests).`);
    if(data.geometry.coordinates.length)map.fitBounds(L.geoJSON(data.geometry).getBounds(),{padding:[35,35],maxZoom:15});
  } catch(error) {
    if(ticket!==version)return;
    $('live').textContent='Route unavailable';message(`${error.message} No straight-line fallback is used.`,true);
  } finally {if(ticket===version){solving=false;updateButtons();}}
}
$('add-form').onsubmit=async event=>{
  event.preventDefault();if(adding||stops.length>=12)return;
  const postcode=$('postcode').value.trim(),label=$('stop-name').value.trim();
  if(!postcode){$('form-status').textContent='Enter a full UK postcode, or click the map.';return;}
  adding=true;updateButtons();$('form-status').textContent='Looking up postcode…';
  try {
    const response=await fetch('/api/postcode?'+new URLSearchParams({q:postcode}),{signal:AbortSignal.timeout(30000)});
    const data=await response.json();if(!response.ok)throw new Error(data.error||'Postcode lookup failed.');
    if(addStop({name:label||data.name,location:data.location})){
      $('postcode').value='';$('stop-name').value='';map.setView(latlng(data.location),16);
    }
  } catch(error){$('form-status').textContent=error.message;}
  finally{adding=false;updateButtons();}
};
$('add-coordinates').onclick=()=>{
  const lat=$('latitude').value.trim(),lon=$('longitude').value.trim();
  if(!lat||!lon||!Number.isFinite(Number(lat))||!Number.isFinite(Number(lon))){$('form-status').textContent='Enter both latitude and longitude as numbers.';return;}
  const point=[Number(lon),Number(lat)];
  if(addStop({name:$('stop-name').value.trim()||`Delivery ${stops.length}`,location:point})){
    $('latitude').value='';$('longitude').value='';$('stop-name').value='';map.setView(latlng(point),16);
  }
};
$('optimize').onclick=optimize;
$('reset').onclick=()=>{stops=clone(initial);$('form-status').textContent='';invalidate('Local example loaded. Press Optimize driving route.');renderStops();fitStops();};
$('clear').onclick=()=>{stops=stops.slice(0,1);invalidate('Deliveries cleared. Add stops to build a new round.');renderStops();};
$('fit').onclick=fitStops;
$('return-depot').onchange=()=>invalidate();
$('service-time').oninput=renderResults;
$('show-baseline').onchange=event=>{if(event.target.checked)baselineLayer.addTo(map);else map.removeLayer(baselineLayer);routeLayer.eachLayer(layer=>layer.bringToFront());};
function csvCell(value){let text=String(value);if(/^[\s]*[=+\-@]/.test(text))text="'"+text;return '"'+text.replaceAll('"','""')+'"';}
$('export').onclick=()=>{
  if(!result)return;
  let elapsed=0;const service=serviceMinutes();
  const rows=[['Order','Stop','Label','Latitude','Longitude','Leg driving minutes','Leg km','Arrival elapsed minutes','Service minutes']];
  result.route.forEach((index,order)=>{
    const leg=result.legs[order-1];if(leg)elapsed+=leg.duration_seconds;
    const p=stops[index];rows.push([order,nameFor(index),p.name,p.location[1],p.location[0],leg?(leg.duration_seconds/60).toFixed(2):0,leg?(leg.distance_meters/1000).toFixed(3):0,(elapsed/60).toFixed(2),order&&index!==0?service:0]);
    if(order&&index!==0)elapsed+=service*60;
  });
  const blob=new Blob(['\uFEFF'+rows.map(row=>row.map(csvCell).join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'}),url=URL.createObjectURL(blob);
  const a=node('a');a.href=url;a.download='route-lab-itinerary.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
};
async function init(){
  try{
    const response=await fetch('/api/config');if(!response.ok)throw new Error('Could not load the local example.');
    const config=await response.json();bounds=config.bounds;initial=config.stops;stops=clone(initial);renderStops();fitStops();await optimize();
  }catch(error){message(error.message,true);$('live').textContent='Unavailable';}
}
// Small read-only inspection surface for the optional browser checks.
window.routeLab={map,get stops(){return clone(stops);},get result(){return clone(result);}};
init();
