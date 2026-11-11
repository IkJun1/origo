"""Self-contained offline WebGL operator panel. No CDN dependencies."""
PAGE = r'''<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>System A · Living World</title>
<style>
:root{font-family:Inter,system-ui,-apple-system,"Noto Sans KR",sans-serif;color-scheme:dark}
*{box-sizing:border-box}body{margin:0;background:#081411;color:#e8f5ed}button,select{font:inherit}
button{cursor:pointer}button:disabled{opacity:.35;cursor:not-allowed}
header{height:76px;display:flex;justify-content:space-between;align-items:center;gap:20px;padding:0 28px;border-bottom:1px solid #28423b;background:#0b1c18}
.logo{font-size:10px;letter-spacing:.25em;color:#83c2a4;font-weight:800}
header h1{font-size:22px;letter-spacing:-.045em;margin:3px 0;font-weight:670}
.subtitle{font-size:12px;color:#8fa89e}
.status{display:flex;gap:20px;align-items:center;color:#c6dfd0;font-size:12px}
.dot{display:inline-block;width:8px;height:8px;background:#8eaa99;border-radius:99px;margin-right:6px}
.dot.on{background:#5cf3a0;box-shadow:0 0 14px #5cf3a088}
.workspace{display:grid;grid-template-columns:minmax(500px,1fr) 308px;max-width:1640px;margin:auto;min-height:calc(100vh - 76px)}
.stage{position:relative;min-height:660px;overflow:hidden;background:radial-gradient(ellipse at 40% 30%,#315b54,#0b2423 70%)}
#world{display:block;width:100%;height:calc(100vh - 76px);min-height:660px;touch-action:none;cursor:grab}
#world:active{cursor:grabbing}
#world.character{cursor:crosshair}
.modeBar{display:flex;gap:8px;pointer-events:auto;align-items:start;flex-wrap:wrap}
.modeBar button{background:#102a28e8;border:1px solid #8bbfa580;color:#e9f8ef;padding:11px 15px;border-radius:10px;font-size:12px;font-weight:700;cursor:pointer}
.modeBar button.active{background:#b7f4c8;color:#103020}
.crosshair{display:none;position:absolute;left:50%;top:50%;width:12px;height:12px;transform:translate(-50%,-50%);pointer-events:none}
.crosshair:before,.crosshair:after{content:"";position:absolute;background:#e5fff0;box-shadow:0 0 5px #13271a}
.crosshair:before{width:1px;height:12px;left:5px}.crosshair:after{height:1px;width:12px;top:5px}
.characterMode .crosshair{display:block}
.keyHelp{position:absolute;left:22px;bottom:130px;font-size:12px;line-height:1.65;color:#e1f0e8;pointer-events:none;background:#0b201bdc;padding:10px 13px;border-radius:10px;border:1px solid #ffffff20}
.keyHelp kbd{display:inline-block;border:1px solid #678a77;border-radius:4px;padding:0 4px;background:#28473b;font-family:inherit}
.proxyTag{color:#ffd3a5;font-size:10px}
@media(max-width:900px){.keyHelp{left:12px;bottom:142px;font-size:10px;padding:8px}}
.touchControls{display:none;position:absolute;left:18px;right:18px;bottom:162px;align-items:end;justify-content:space-between;pointer-events:none;z-index:4}
.touchStick{width:114px;height:114px;border:1px solid #d7ffe177;border-radius:50%;background:#0a2b2388;pointer-events:auto;touch-action:none;position:relative}
.touchStick i{position:absolute;left:35px;top:35px;width:43px;height:43px;border-radius:50%;background:#b7efc7aa;box-shadow:0 0 12px #0b332c;pointer-events:none}
.touchActions{display:flex;gap:9px;pointer-events:auto;align-items:end}
.touchActions button{width:61px;height:61px;border-radius:50%;border:1px solid #bde9cc80;background:#173d33b8;color:#f5fff6;font-size:14px;font-weight:700;touch-action:manipulation}
@media(pointer:coarse){.characterMode .touchControls{display:flex}.characterMode .keyHelp{display:none}}

.viewportTop{position:absolute;top:20px;left:22px;right:22px;display:flex;justify-content:space-between;gap:12px;pointer-events:none}
.tag{background:#102a28d9;border:1px solid #ffffff20;backdrop-filter:blur(10px);padding:10px 13px;border-radius:9px;color:#d8e8dc;font-size:12px}
.tag strong{color:#fff;font-size:14px}.tag em{font-style:normal;color:#9fd3b0}
.fallback{position:absolute;inset:25% 18%;background:#101e1ae8;border-radius:16px;padding:20px;display:none}
.fallback img{width:100%}.fallback p{color:#c7d8cf}
.bottom{position:absolute;left:22px;right:22px;bottom:20px;background:#0c221de8;backdrop-filter:blur(20px);border:1px solid #396050;border-radius:15px;padding:14px 16px}
.controlLine{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.controlLine button,.controlLine select{border:1px solid #446354;background:#1b3930;color:#e9f7ec;border-radius:8px;padding:8px 12px}
.controlLine button.primary{background:#9bedac;color:#092518;font-weight:750;border-color:#a7ffc0}
.controlLine button.active{background:#357359;border-color:#90e8ab}
.controlLine select{min-width:80px}.controlLine .grow{flex:1}
.micro{font-size:11px;color:#a7bdb3}
progress{width:100%;height:3px;accent-color:#6ad694;display:none}
aside{background:#101d19;border-left:1px solid #2d4b3b;min-height:calc(100vh - 76px);padding:22px 20px;overflow:auto}
.section{margin-bottom:24px}h2{margin:0 0 12px;font-size:13px;color:#a5c6b5;letter-spacing:.04em;text-transform:uppercase}
.metricRow{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:12px}
.metric{background:#172820;border:1px solid #284136;padding:12px;border-radius:10px}
.metric label{display:block;color:#9ab3a5;font-size:11px;margin-bottom:6px}
.metric strong{display:block;font-size:20px;letter-spacing:-.03em}
.entity{display:flex;align-items:center;justify-content:space-between;padding:10px 8px;border-bottom:1px solid #284137;gap:8px;cursor:pointer;border-radius:5px}
.entity:hover,.entity.selected{background:#244537}
.entity span{font-size:13px}.entity small{font-size:11px;color:#abc0b1}
.pill{color:#d0e3d5;background:#264e38;padding:4px 7px;border-radius:6px;font-size:10px}
.buttonGrid{display:grid;grid-template-columns:1fr 1fr;gap:7px}
.buttonGrid button{border:1px solid #3a6152;background:#1e4033;color:#dcece0;border-radius:8px;padding:10px 7px;font-size:12px}
.details{background:#14281f;padding:12px;border-radius:9px;color:#b6d1bf;line-height:1.65;font-size:12px;overflow-wrap:anywhere}
details{font-size:12px;color:#bdccbf}pre{max-height:310px;overflow:auto;background:#0a1613;padding:10px;border-radius:8px;font-size:11px;white-space:pre-wrap}
.legend{color:#9ab1a2;font-size:11px;line-height:1.7}
.labels{position:absolute;inset:0;pointer-events:none;overflow:hidden}
.tag{position:absolute;transform:translate(-50%,-100%);background:#0c221dd9;border:1px solid #396050;border-radius:8px;padding:3px 7px;font-size:11px;line-height:1.35;color:#d8eadf;white-space:nowrap}
.tag small{display:block;color:#e5b86a;font-size:10px}
.stationList div{display:flex;justify-content:space-between;gap:8px;font-size:12px;padding:3px 0;border-bottom:1px solid #22392f}
.stationList small{color:#e5b86a}
#error{color:#ffbdad;font-size:11px;padding-top:5px;min-height:15px}
@media(max-width:900px){header{padding:0 15px;height:70px}.status{display:none}.workspace{display:block}.stage{min-height:530px}#world{height:66vh;min-height:530px}aside{min-height:auto;border-left:0;border-top:1px solid #2d4b3b}.bottom{left:12px;right:12px;bottom:12px;padding:10px}.viewportTop{left:12px;right:12px;top:12px}}
</style></head>
<body>
<header><div><div class="logo">HUMAN SIMULATION / SYSTEM A</div><h1>Living World <span id="viewLabel" style="font-size:12px;font-weight:450;color:#91afa0">· 관찰자 모드</span></h1></div><div class="status"><span><span class="dot" id="liveDot"></span><span id="runStatus">일시정지</span></span><span id="engineLabel">물리 엔진 확인 중 · 실제 월드 상태</span></div></header>
<div class="workspace">
<section class="stage">
<canvas id="world" aria-label="지형과 물체를 회전하여 관찰하는 3차원 시뮬레이션 화면"></canvas>
<div id="labels" class="labels" aria-hidden="true"></div>
<div class="viewportTop"><div class="tag"><strong>3D WORLD · <span id="viewModeName">OBSERVER</span></strong><div class="micro" id="viewportHelp">드래그: 회전 · 스크롤: 확대/축소</div><div class="proxyTag">산·숲·강·동굴의 배경 장식은 시각 프록시</div></div><div class="modeBar"><button id="viewSwitch" title="F 키로 관찰자/캐릭터 전환">F · 캐릭터 시점</button><div class="tag">세계 시간<br><strong id="clock">0.00 s</strong><br><em id="daylight">기온 계산 중</em></div></div></div>
<div class="crosshair" aria-hidden="true"></div>
<div id="touchControls" class="touchControls" aria-label="터치 조작">
 <div id="touchStick" class="touchStick" aria-label="이동 조이스틱"><i id="touchKnob"></i></div>
 <div class="touchActions"><button id="touchInteract" aria-label="근처 물체 밀기">밀기</button><button id="touchJump" aria-label="점프">점프</button></div>
</div>
<div class="keyHelp" id="keyHelp"><kbd>마우스</kbd> 회전 · <kbd>W A S D</kbd> 이동 · <kbd>F</kbd> 시점 전환 · <kbd>E</kbd> 가까운 물체 밀기 · <kbd>Space</kbd> 점프</div>
<div class="fallback" id="fallback"><p>이 브라우저에서는 WebGL을 사용할 수 없어 RGB 센서 화면으로 표시합니다.</p><img id="camera" alt="실제 월드 RGB 카메라 관찰 화면"></div>
<div class="bottom">
 <div class="controlLine">
  <button id="playButton" class="primary" aria-label="재생">▶ 재생</button>
  <button id="pauseButton" aria-label="일시정지">Ⅱ 정지</button>
  <button id="stepButton" title="0.1초 실제 물리 계산">＋ 0.1초</button>
  <span class="micro">배속</span>
  <button id="slowerButton" aria-label="배속 낮추기" title="배속 낮추기">−</button>
  <select id="speed" aria-label="재생 배속"><option value=".25">0.25×</option><option value=".5">0.5×</option><option value="1" selected>1×</option><option value="2">2×</option><option value="4">4×</option><option value="8">8×</option></select>
  <button id="fasterButton" aria-label="배속 높이기" title="배속 높이기">＋</button>
  <span class="grow"></span>
  <button id="resetCamera" title="관찰 위치 초기화">◎ 시점 초기화</button>
 </div>
 <div class="micro" style="margin-top:9px" id="playHint">일시정지 중 · 재생을 누르면 실제 월드 시간이 진행됩니다. 높은 배속은 CPU 성능에 따라 느려질 수 있습니다.</div>
 <progress id="progress"></progress><div id="error" role="status"></div>
</div>
</section>
<aside>
<div class="section"><h2>세계 상태</h2>
<div class="metricRow"><div class="metric"><label>활성 객체</label><strong id="bodyCount">—</strong></div><div class="metric"><label>개별 식물 / 동물</label><strong id="lifeCount">—</strong></div></div>
<div class="metricRow"><div class="metric"><label>표면수</label><strong id="waterVolume">—</strong></div><div class="metric"><label>평균 기온</label><strong id="temp">—</strong></div></div>
<div class="legend">실제 지형·물체·소규모 수면은 기존 물리 모델의 상태를 따릅니다. 넓어진 숲·산·강·동굴, 캐릭터 외형은 <b>시각 프록시</b>이며 해당 모형의 충돌·유체·생태 시뮬레이션 완료를 의미하지 않습니다. 캐릭터 이동과 주변 동적 물체에 가하는 힘은 실제 물리 엔진의 강체 상태에 반영됩니다.</div>
</div>
<div class="section"><h2>배치된 실험 요소 · 시각 프록시</h2><div id="stationList" class="stationList"></div>
<p class="legend">EXP01~EXP10 표시물과 강·동굴은 위치만 잡아 둔 <b>시각 프록시</b>입니다. 충돌·물리·화학이 없고, 기능은 이후 코드로 붙입니다.</p></div>
<div class="section"><h2>주변 개체 · 클릭하면 따라가기</h2><div id="entities"></div><div id="selected" class="details" style="margin-top:9px">개체를 선택하면 위치와 상태를 보여줍니다.</div></div>
<div class="section"><h2>실험실 고급 조작 · 캐릭터 조작은 키보드 사용</h2><div class="buttonGrid">
<button id="moveDeer">사슴 이동 목표</button><button id="pushStone">돌에 힘 주기</button>
<button id="saveButton">상태 저장</button><button id="restoreButton">저장 복원</button>
<button id="resetButton">월드 초기화</button><button id="showSensor">RGB 센서 확인</button>
</div></div>
<div class="section" id="gripperControls" style="display:none">
<h2>실제 물리 그리퍼</h2>
<div class="buttonGrid">
<button id="closeGrip">근접 물체 잡기</button>
<button id="pushGrip">몸 방향으로 밀기</button>
<button id="openGrip">잡은 물체 놓기</button>
<button id="verifyGrip">행동 재현 검사</button>
</div>
<p class="legend">실제 접점과 양방향 힘 전달을 사용합니다. 연결선은 물리 제약의 시각화이며 손가락을 뜻하지 않습니다.</p>
</div>
<details><summary>실험 진단 데이터 보기</summary><pre id="state">Loading...</pre></details>
<div class="legend" style="margin-top:16px">이 화면은 관찰자 전용이며 물체 ID를 볼 수 있습니다. System B/C에 전달되는 감각 정보와 별개입니다. 물리 엔진의 높은 정확도를 보장하는 화면이 아닙니다.</div>
</aside>
</div>
<script>
(function(){
"use strict";
var canvas=document.getElementById("world"),fallback=document.getElementById("fallback"),gl=canvas.getContext("webgl",{antialias:true,alpha:false});
var latest=null,report=null,selection=null,paused=true,busy=false,refreshing=false,lastActionWall=performance.now(),lastUpdateWall=0;
var yaw=-0.91,pitch=.58,distance=46,pivot=[0,0,0],vertexData=[],waterData=[],buffer=null,program=null;
var viewMode="observer",pressed=Object.create(null),jumpPending=false,frameWall=performance.now();
var smoothHead=null,geometryRevision=0,gpuBatches=Object.create(null),serverQueue=Promise.resolve();
var staticOpaque=[],staticWater=[],staticRevision=0,staticSignature=null;
var staticAge=0;
var lastMatrix=null,lastEye=[0,0,0],labelSignature=null,labelItems=[],rateSamples=[];
var stickAxis=[0,0];
var $=function(id){return document.getElementById(id);};
function error(e){$("error").textContent=String(e&&e.message||e||"오류");}
function setStatus(){$("liveDot").className="dot"+(paused?"":" on");$("runStatus").textContent=paused?"일시정지":"재생 중";$("playButton").classList.toggle("active",!paused);$("pauseButton").classList.toggle("active",paused);}
async function jsonGet(url){var r=await fetch(url,{cache:"no-store"});if(!r.ok)throw Error(url+": HTTP "+r.status+" "+(await r.text()));return r.json();}
async function post(url,data){var r=await fetch(url,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)});if(!r.ok)throw Error(url+": "+(await r.text()));return r.json();}
function command(url,payload){var answer=serverQueue.then(function(){return post(url,payload);});serverQueue=answer.catch(function(){});return answer;}
function norm(a){var n=Math.hypot(a[0],a[1],a[2]);return n>1e-9?a.map(function(v){return v/n;}):[0,0,1];}
function sub(a,b){return [a[0]-b[0],a[1]-b[1],a[2]-b[2]];}
function cross(a,b){return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];}
function dot(a,b){return a[0]*b[0]+a[1]*b[1]+a[2]*b[2];}
function add(a,b){return [a[0]+b[0],a[1]+b[1],a[2]+b[2]];}
function mul(a,k){return [a[0]*k,a[1]*k,a[2]*k];}
function rgb(c){return [(c[0]||0)/255,(c[1]||0)/255,(c[2]||0)/255];}
function triangle(a,b,c,col,liquid){var n=norm(cross(sub(b,a),sub(c,a))),dst=liquid?waterData:vertexData;
 for(var p of [a,b,c])dst.push(p[0],p[1],p[2],n[0],n[1],n[2],col[0],col[1],col[2],liquid?.70:1);
}
function qrot(v,q){var u=[q[1],q[2],q[3]],t=mul(cross(u,v),2);return add(add(v,mul(t,q[0])),cross(u,t));}
function sphere(center,scale,color,orientation){
 var rings=7,segments=11,q=orientation||[1,0,0,0];
 function sample(i,j){var a=Math.PI*i/rings,b=2*Math.PI*j/segments;
 var raw=[Math.sin(a)*Math.cos(b)*scale[0],Math.sin(a)*Math.sin(b)*scale[1],Math.cos(a)*scale[2]];
 return add(center,qrot(raw,q));}
 for(var i=0;i<rings;i++)for(var j=0;j<segments;j++){
 var a=sample(i,j),b=sample(i+1,j),c=sample(i+1,j+1),d=sample(i,j+1);
 triangle(a,b,c,color,false);triangle(a,c,d,color,false);
 }
}
function rod(a,b,r,color){var axis=norm(sub(b,a)),reference=Math.abs(axis[2])>.90?[1,0,0]:[0,0,1],u=norm(cross(axis,reference)),v=norm(cross(axis,u)),segments=9;
 function ring(pos,i){var angle=2*Math.PI*i/segments;return add(pos,add(mul(u,Math.cos(angle)*r),mul(v,Math.sin(angle)*r)));}
 for(var i=0;i<segments;i++){var p=ring(a,i),q=ring(a,i+1),s=ring(b,i+1),t=ring(b,i);
 triangle(p,q,s,color,false);triangle(p,s,t,color,false);triangle(a,q,p,color,false);triangle(b,t,s,color,false);}
}
function cone(base,height,r,color){var tip=[base[0],base[1],base[2]+height],n=11;
 for(var i=0;i<n;i++){var a=i*2*Math.PI/n,b=(i+1)*2*Math.PI/n,p=[base[0]+Math.cos(a)*r,base[1]+Math.sin(a)*r,base[2]],q=[base[0]+Math.cos(b)*r,base[1]+Math.sin(b)*r,base[2]];triangle(p,q,tip,color,false);}
}
function local(v){return [v[0]-64,v[1]-64,v[2]];}
function box(center,size,color){var h=mul(size,.5),c=center,v=[];
 for(var i=0;i<8;i++)v.push([c[0]+((i&1)?h[0]:-h[0]),c[1]+((i&2)?h[1]:-h[1]),c[2]+((i&4)?h[2]:-h[2])]);
 for(var f of [[0,2,3,1],[4,5,7,6],[0,1,5,4],[2,6,7,3],[0,4,6,2],[1,3,7,5]]){
  triangle(v[f[0]],v[f[1]],v[f[2]],color,false);triangle(v[f[0]],v[f[2]],v[f[3]],color,false);}
}
// EXP01-EXP10 stations are VISUAL PLACEHOLDERS: no World body, collision or physics behind them.
function drawStations(stations){
 for(var station of stations||[])for(var part of station.parts){
  var col=rgb(part.color);
  if(part.shape==="sphere")sphere(local(part.center),part.scale,col);
  else if(part.shape==="box")box(local(part.center),part.size,col);
  else if(part.shape==="rod")rod(local(part.a),local(part.b),part.radius,col);
  else if(part.shape==="cone")cone(local(part.base),part.height,part.radius,col);
 }
}
function canopy(p){var pos=local(p.position),tree=p.species==="tree"||p.species==="shrub",h=Math.max(.2,p.physical_stem_height_m),mass=Math.max(0,p.carbon_kg);
 if(tree){var height=Math.max(.9,Math.min(2.,h*.75+.6)),radius=Math.max(.38,Math.min(1.25,Math.sqrt(mass)*.6));
 var origin=[pos[0],pos[1],pos[2]+h*.70];
 sphere(origin,[radius,radius,height*.53],[.16,.34,.18]);sphere([origin[0]-.32*radius,origin[1],origin[2]+.20],[radius*.7,radius*.7,height*.45],[.20,.42,.20]);
 sphere([origin[0]+.26*radius,origin[1]+.22*radius,origin[2]+.12],[radius*.72,radius*.72,height*.42],[.24,.48,.21]);
 }else{var count=16,spread=Math.max(.24,Math.min(.85,.20+mass*.65));
 for(var i=0;i<count;i++){var phase=i*2.39996,rad=Math.sqrt((i+.5)/count)*spread,x=pos[0]+Math.cos(phase)*rad,y=pos[1]+Math.sin(phase)*rad,z=pos[2];
 rod([x,y,z],[x+Math.cos(phase)*.05,y+Math.sin(phase)*.05,z+.19+mass*.16],.018,[.25,.46+(i%3)*.04,.14]);}}
}
function deer(body){var c=local(body.position),r=body.radius,coat=[.48,.33,.20],darker=[.34,.22,.13];
 sphere(c,[r*.65,r*1.45,r*.64],coat);
 sphere([c[0],c[1]+r*.90,c[2]+r*.42],[r*.40,r*.45,r*.38],coat);
 for(var x of [-.38,.38])for(var y of [-.70,.65]){
 var start=[c[0]+x*r,c[1]+y*r,c[2]-.30*r];
 rod(start,[start[0],start[1],start[2]-1.05*r],.065*r,darker);
 }
 for(var x of [-1,1]){var ear=[c[0]+x*r*.30,c[1]+r*1.18,c[2]+r*.63];rod(ear,[ear[0]+x*r*.22,ear[1]+r*.14,ear[2]+r*.24],.05*r,darker);}
}
function groundHeight(x,y){if(!latest)return 0;var t=latest.terrain,ix=Math.round((x-t.origin[0])/t.pitch_m),iy=Math.round((y-t.origin[1])/t.pitch_m);
 ix=Math.max(0,Math.min(t.heights_m.length-1,ix));iy=Math.max(0,Math.min(t.heights_m[0].length-1,iy));return t.heights_m[ix][iy];}
function rand(k){var x=Math.sin((k+1)*127.1+(latest.seed%1009)*19.19)*43758.5453;return x-Math.floor(x);}
// Scenic mountains, forest, cave and river are VISUAL PROXIES ONLY.
// The underlying terrain heightfield and registered World bodies stay true.
function drawLandscape(){
 if(!latest||!latest.landscape)return;
 var scenery=latest.landscape;
 for(var peak of scenery.mountains){
  var center=local([peak.x,peak.y,groundHeight(peak.x,peak.y)]);
  var N=20,outer=peak.radius_m,half=outer*.53;
  var summit=[center[0]-outer*.12,center[1]+outer*.08,
              center[2]+peak.height_m];
  var ridge=[center[0]+outer*.14,center[1]-outer*.09,
             center[2]+peak.height_m*.62];
  for(var k=0;k<N;k++){
   var theta=k*2*Math.PI/N,next=(k+1)*2*Math.PI/N;
   var p=[center[0]+Math.cos(theta)*outer,
          center[1]+Math.sin(theta)*outer,
          groundHeight(peak.x+Math.cos(theta)*outer,
                       peak.y+Math.sin(theta)*outer)];
   var q=[center[0]+Math.cos(next)*outer,
          center[1]+Math.sin(next)*outer,
          groundHeight(peak.x+Math.cos(next)*outer,
                       peak.y+Math.sin(next)*outer)];
   var col=k%5===0?[.36,.36,.33]:k%3===0?[.29,.35,.31]:[.35,.39,.33];
   triangle(p,q,ridge,col,false);
   triangle(p,ridge,summit,k%4===0?[.47,.49,.45]:col,false);
  }
 }
 for(var tree of scenery.forest){
  var pos=local(tree.position),height=3.5*tree.scale,
      colors=[[.19,.36,.25],[.17,.30,.23],[.25,.40,.22]],
      green=colors[tree.tone%3];
  rod(pos,[pos[0],pos[1],pos[2]+height*.66],.13*tree.scale,[.36,.27,.18]);
  cone([pos[0],pos[1],pos[2]+height*.38],
       height*.70,1.18*tree.scale,green);
  cone([pos[0],pos[1],pos[2]+height*.70],
       height*.43,.83*tree.scale,
       [Math.min(.65,green[0]+.045),green[1]+.065,green[2]+.02]);
 }
 for(var stone of scenery.boulders){
  var pos=local(stone.position),size=.4*stone.scale;
  sphere([pos[0],pos[1],pos[2]+size*.35],
         [size*1.1,size*.85,size*.55],[.43,.46,.43]);
 }
 var cave=scenery.cave,p=local(cave.position);
 // A dark facade, NOT a navigable carved volume or tunnel collider.
 var width=cave.opening_width_m,high=cave.opening_height_m,ns=15;
 var behind=[p[0],p[1]-.07,p[2]+high*.20];
 for(var c=0;c<ns;c++){
  var a=Math.PI*c/ns,b=Math.PI*(c+1)/ns;
  var e1=[p[0]+Math.cos(a)*width*.5,p[1],p[2]+Math.sin(a)*high];
  var e2=[p[0]+Math.cos(b)*width*.5,p[1],p[2]+Math.sin(b)*high];
  triangle(behind,e1,e2,[.035,.055,.061],false);
  rod(e1,e2,.19,[.43,.42,.37]);
 }
 drawStations(scenery.stations);
 var river=scenery.river.centerline;
 for(var r=0;r<river.length-1;r++){
  var u=river[r],v=river[r+1],dir=norm([v[0]-u[0],v[1]-u[1],0]);
  var perpendicular=[-dir[1],dir[0],0],w=scenery.river.width_m/2;
  var p1=local(u),p2=local(v);
  p1[2]+=.07;p2[2]+=.07;
  var a=add(p1,mul(perpendicular,w)),b=sub(p1,mul(perpendicular,w));
  var c=sub(p2,mul(perpendicular,w)),d=add(p2,mul(perpendicular,w));
  triangle(a,b,c,[.14,.43,.55],true);triangle(a,c,d,[.14,.43,.55],true);
 }
}
function explorerSilhouette(body){
 var center=local(body.position),r=body.radius_m,z=center[2]-r;
 var dark=[.16,.32,.29],linen=[.63,.70,.58],skin=[.82,.64,.49];
 var velocity=body.velocity_m_s||[0,0,0],speed=Math.hypot(velocity[0],velocity[1]);
 var facing=speed>.15?[velocity[0]/speed,velocity[1]/speed]:[0,1];
 var right=[-facing[1],facing[0]];
 var stride=Math.min(.24,.075*speed)*Math.sin((latest.time_s||0)*8);
 // Render-only biped proxy; authoritative collision remains a sphere.
 sphere([center[0],center[1],z+1.70],[.20,.20,.21],skin);
 rod([center[0],center[1],z+.82],
     [center[0],center[1],z+1.46],.23,linen);
 for(var side of [-1,1]){
  var offset=mul([right[0],right[1],0],side);
  var motion=mul([facing[0],facing[1],0],side*stride);
  var hip=add([center[0],center[1],z+.83],mul(offset,.12));
  var knee=add(add([center[0],center[1],z+.43],
                   mul(offset,.15)),mul(motion,.42));
  var sole=add(add([center[0],center[1],z+.06],
                   mul(offset,.18)),motion);
  rod(hip,knee,.105,dark);rod(knee,sole,.09,dark);
  var shoulder=add([center[0],center[1],z+1.34],mul(offset,.25));
  var elbow=add(add([center[0],center[1],z+1.06],
                     mul(offset,.30)),mul(motion,-.5));
  var hand=add(add([center[0],center[1],z+.83],
                    mul(offset,.33)),mul(motion,-.85));
  rod(shoulder,elbow,.082,skin);rod(elbow,hand,.067,skin);
 }
}

function build(){
 if(!latest)return;
 var t=latest.terrain;
 // Region topology, terrain and scenic world dressing are normally static.
 // Hash the supplied geometry contents (not just time) so actual terrain
 // edits invalidate the cache without re-tessellating every playback tick.
 var signature=JSON.stringify([latest.seed,t.heights_m,t.origin,t.pitch_m,latest.landscape]);
 if(signature!==staticSignature){
  vertexData=[];waterData=[];
  var z=t.heights_m,n=z.length,m=z[0].length,pitch=t.pitch_m,x0=t.origin[0]-64,y0=t.origin[1]-64;
 for(var i=0;i<n-1;i++)for(var j=0;j<m-1;j++){
 var a=[x0+i*pitch,y0+j*pitch,z[i][j]],b=[x0+(i+1)*pitch,y0+j*pitch,z[i+1][j]],c=[x0+(i+1)*pitch,y0+(j+1)*pitch,z[i+1][j+1]],d=[x0+i*pitch,y0+(j+1)*pitch,z[i][j+1]];
 var steep=Math.abs(z[i][j]-z[i+1][j])+Math.abs(z[i][j]-z[i][j+1]);
 var col=steep>.28?[.34,.37,.31]:[.24+(i%4)*.008,.37+(j%4)*.007,.22];
 triangle(a,b,c,col,false);triangle(a,c,d,col,false);
 }
 drawLandscape();
 // A few blades are a *visual texture*, not new biological bodies.
 for(var k=0;k<75;k++){var gx=51+rand(k*2)*26,gy=51+rand(k*2+1)*26,gz=groundHeight(gx,gy),a=local([gx,gy,gz]);
 for(var blade=0;blade<2;blade++){var offset=.10*blade,height=.14+rand(k+blade*343)*.15;
 triangle([a[0]+offset,a[1],a[2]],[a[0]+offset-.065,a[1]+.07,a[2]],[a[0]+offset+.05,a[1]+.02,a[2]+height],[.24,.44,.18],false);}}
  staticOpaque=vertexData;staticWater=waterData;
  staticSignature=signature;staticRevision++;
 }
 vertexData=[];waterData=[];
 if(latest.water){
 var w=latest.water,depth=w.depth_m,bed=w.bed_height_m;
 for(var i=0;i<depth.length;i++)for(var j=0;j<depth[0].length;j++){
 if(depth[i][j]<.001)continue;
 var x=w.origin[0]+w.pitch_m*i-64,y=w.origin[1]+w.pitch_m*j-64,h=bed[i][j]+depth[i][j]+.005,p=w.pitch_m*.49;
 var a=[x-p,y-p,h],b=[x+p,y-p,h],c=[x+p,y+p,h],d=[x-p,y+p,h];
 triangle(a,b,c,[.17,.54,.67],true);triangle(a,c,d,[.17,.54,.67],true);
 }}
 for(var b of latest.bodies){
 var loc=local(b.position),col=rgb(b.color);
 if(b.kind==="animal"){deer(b);continue;}
 if(b.id==="explorer_avatar"){if(viewMode!=="character")explorerSilhouette(b);continue;}
 if(b.mesh){
 var verts=b.mesh.vertices,tri=b.mesh.triangles,colors=b.mesh.triangle_colors;
 for(var z=0;z<tri.length;z++){var row=tri[z];triangle(
  add(loc,qrot(verts[row[0]],b.quaternion_wxyz)),
  add(loc,qrot(verts[row[1]],b.quaternion_wxyz)),
  add(loc,qrot(verts[row[2]],b.quaternion_wxyz)),rgb(colors[z]),false);}
 }else if(b.id!=="observer"){sphere(loc,[b.radius_m,b.radius_m,b.radius_m],col,b.quaternion_wxyz);}
 }
 for(var plant of latest.plants)canopy(plant);
 for(var grip of (latest.grasps||[])){
  var ga=local(grip.anchor_a_world_m),gb=local(grip.anchor_b_world_m);
  sphere(ga,[.028,.028,.028],[.99,.81,.19]);
  sphere(gb,[.028,.028,.028],[.91,.42,.18]);
  if(Math.hypot(ga[0]-gb[0],ga[1]-gb[1],ga[2]-gb[2])>.001)
   rod(ga,gb,.012,[.95,.66,.23]);
 }
 geometryRevision++;
}
function compile(type,src){var sh=gl.createShader(type);gl.shaderSource(sh,src);gl.compileShader(sh);if(!gl.getShaderParameter(sh,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(sh));return sh;}
function initGL(){
 if(!gl){fallback.style.display="block";return;}
 var vs="attribute vec3 aPos;attribute vec3 aNormal;attribute vec4 aColor;uniform mat4 uMatrix;uniform vec3 uEye;varying vec4 vColor;varying float vDist;void main(){gl_Position=uMatrix*vec4(aPos,1.0);vec3 n=normalize(aNormal);float light=max(0.0,dot(n,normalize(vec3(0.35,0.28,1.0))));vColor=vec4(aColor.rgb*(0.48+0.52*light),aColor.a);vDist=distance(aPos,uEye);}";
 var fs="precision mediump float;varying vec4 vColor;varying float vDist;void main(){float fog=clamp((vDist-25.0)/63.0,0.0,0.65);gl_FragColor=vec4(mix(vColor.rgb,vec3(0.55,0.70,0.65),fog),vColor.a);}";
 program=gl.createProgram();gl.attachShader(program,compile(gl.VERTEX_SHADER,vs));gl.attachShader(program,compile(gl.FRAGMENT_SHADER,fs));gl.linkProgram(program);
 if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(program));
 gl.useProgram(program);buffer=gl.createBuffer();gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.LEQUAL);
}
function perspective(fov,aspect,near,far){var f=1/Math.tan(fov/2),q=1/(near-far);return [f/aspect,0,0,0,0,f,0,0,0,0,(far+near)*q,-1,0,0,2*far*near*q,0];}
function view(eye,target){var z=norm(sub(eye,target)),x=norm(cross([0,0,1],z)),y=cross(z,x);
 return [x[0],y[0],z[0],0,x[1],y[1],z[1],0,x[2],y[2],z[2],0,-dot(x,eye),-dot(y,eye),-dot(z,eye),1];}
function matrixMul(a,b){var o=new Array(16).fill(0);for(var c=0;c<4;c++)for(var r=0;r<4;r++)for(var k=0;k<4;k++)o[c*4+r]+=a[k*4+r]*b[c*4+k];return o;}
function drawData(data,kind,revision){
 if(!data.length)return;
 var batch=gpuBatches[kind];
 if(!batch){batch={buffer:gl.createBuffer(),revision:-1,count:0};gpuBatches[kind]=batch;}
 gl.bindBuffer(gl.ARRAY_BUFFER,batch.buffer);
 // The World geometry is uploaded only after a server snapshot. Camera
 // motion still renders at the display refresh rate with no new GPU upload.
 if(batch.revision!==revision){
  gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(data),
                kind==="land"||kind==="scenic" ? gl.STATIC_DRAW : gl.DYNAMIC_DRAW);
  batch.count=data.length/10;batch.revision=revision;
 }
 var stride=40,attrs=[["aPos",3,0],["aNormal",3,12],["aColor",4,24]];
 for(var a of attrs){var loc=gl.getAttribLocation(program,a[0]);gl.enableVertexAttribArray(loc);gl.vertexAttribPointer(loc,a[1],gl.FLOAT,false,stride,a[2]);}
 gl.drawArrays(gl.TRIANGLES,0,batch.count);
}
function render(){
 if(!gl||!latest)return;
 var scale=Math.min(2,window.devicePixelRatio||1),width=Math.max(1,Math.round(canvas.clientWidth*scale)),height=Math.max(1,Math.round(canvas.clientHeight*scale));
 if(canvas.width!==width||canvas.height!==height){canvas.width=width;canvas.height=height;gl.viewport(0,0,width,height);}
 var eye,target;
 if(viewMode==="character"&&latest.explorer_id){
  var explorer=latest.bodies.find(function(b){return b.id===latest.explorer_id;});
  if(explorer){
   var head=add(local(explorer.position),[0,0,1.17]);
   if(!smoothHead)smoothHead=head.slice();
   eye=smoothHead;
   target=add(eye,[-Math.cos(yaw)*Math.cos(pitch),
                   -Math.sin(yaw)*Math.cos(pitch),-Math.sin(pitch)]);
  }
 }
 if(!eye){
  eye=add(pivot,[Math.cos(yaw)*Math.cos(pitch)*distance,
                 Math.sin(yaw)*Math.cos(pitch)*distance,Math.sin(pitch)*distance]);
  target=pivot;
 }
 var m=matrixMul(perspective(Math.PI/3,width/height,.07,550),view(eye,target));
 lastMatrix=m;lastEye=eye;
 gl.useProgram(program);gl.uniformMatrix4fv(gl.getUniformLocation(program,"uMatrix"),false,new Float32Array(m));
 gl.uniform3fv(gl.getUniformLocation(program,"uEye"),new Float32Array(eye));
 gl.clearColor(.46,.65,.67,1);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
 gl.disable(gl.BLEND);gl.depthMask(true);
 drawData(staticOpaque,"land",staticRevision);
 drawData(vertexData,"opaque",geometryRevision);
 gl.enable(gl.BLEND);gl.blendFunc(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA);gl.depthMask(false);
 drawData(staticWater,"scenic",staticRevision);
 drawData(waterData,"water",geometryRevision);gl.depthMask(true);
}
function choose(id){selection=id;var obj=latest&&latest.bodies.find(function(b){return b.id===id;});
 if(obj){pivot=local(obj.position);distance=Math.max(4,Math.min(distance,19));}
 showEntities();render();}
function showEntities(){if(!latest)return;
 var container=$("entities");container.textContent="";
 var objects=latest.bodies.filter(function(b){return b.id!=="observer";});
 for(var body of objects){var el=document.createElement("div");el.className="entity"+(selection===body.id?" selected":"");
 var name=document.createElement("span"),meta=document.createElement("small");
 var kind=body.kind==="animal"?"동물":body.kind==="plant"?"식물":"물체";
 name.textContent=body.id.replace("animal:","").replace("plant:","");meta.textContent=kind;
 el.appendChild(name);el.appendChild(meta);el.addEventListener("click",function(){choose(body.id);});container.appendChild(el);}
 var selected=objects.find(function(b){return b.id===selection;});
 $("selected").textContent=selected?selected.id+" · "+selected.material+" · 위치 ["+selected.position.map(function(v){return Number(v).toFixed(2);}).join(", ")+"] m":"물체를 클릭하면 시점이 따라갑니다.";
}
function fmt(n,digits){return Number(n).toFixed(digits===undefined?2:digits);}
async function refreshScene(){
 if(refreshing)return;
 refreshing=true;
 try{
 var full=!latest||staticAge>=24;
 var result=await Promise.all([
   jsonGet(full?"/api/scene3d":"/api/scene3d?dynamic=1"),
   jsonGet("/api/state")]);
 if(!full && !result[0].terrain){
   result[0].terrain=latest.terrain;
   result[0].landscape=latest.landscape;
 }
 if(full)staticAge=0;
 staticAge++;
 latest=result[0];report=result[1];build();render();
 $("clock").textContent=fmt(latest.time_s,2)+" s";
 $("daylight").textContent=report.weather?"기온 "+fmt(report.weather.ambient_k-273.15,1)+" °C":"환경 관찰 중";
 $("bodyCount").textContent=latest.bodies.length;
 $("lifeCount").textContent=latest.plants.length+" / "+latest.animals.length;
 $("waterVolume").textContent=latest.water?fmt(latest.water.volume_m3,2)+" m³":"—";
 $("temp").textContent=report.weather?fmt(report.weather.ambient_k-273.15,1)+" °C":"—";
 $("state").textContent=JSON.stringify(report,null,2);
 $("gripperControls").style.display=report.scene==="living-gripper"?"block":"none";
 showEntities();syncLabels();noteRate();lastUpdateWall=performance.now();$("error").textContent="";
 $("engineLabel").textContent=(latest.mechanics_backend==="chrono"?"Chrono 물리 엔진":"CPU 기준선 물리")+" · 실제 월드 상태";
 }catch(e){error(e);}finally{refreshing=false;}
}
function stop(){paused=true;setStatus();}
function play(){paused=false;lastActionWall=performance.now();rateSamples=[];setStatus();}
$("playButton").addEventListener("click",play);
$("pauseButton").addEventListener("click",stop);
$("speed").addEventListener("change",function(){lastActionWall=performance.now();});
function nudgeSpeed(direction){
 var speeds=[.25,.5,1,2,4,8],current=Number($("speed").value),index=speeds.indexOf(current);
 index=Math.max(0,Math.min(speeds.length-1,index+direction));
 $("speed").value=String(speeds[index]);lastActionWall=performance.now();
}
$("slowerButton").addEventListener("click",function(){nudgeSpeed(-1);});
$("fasterButton").addEventListener("click",function(){nudgeSpeed(1);});
async function action(url,payload){
 try{
  await command(url,payload);
  if(url==="/api/reset"||url==="/api/restore")staticAge=1e6;
  await refreshScene();
  $("error").textContent="";
 }catch(e){error(e);}
}
$("stepButton").onclick=function(){action("/api/step",{seconds:.1});};
$("moveDeer").onclick=function(){action("/api/goal",{animal_id:"deer_1",target_xy:[65.5,62.5]});};
$("pushStone").onclick=function(){action("/api/force",{id:"stone",force:[0,120,120]});};
$("closeGrip").onclick=function(){action("/api/grip",{actor_id:"actor_body",command:"close"});};
$("pushGrip").onclick=function(){action("/api/local-force",{id:"actor_body",force_n_local:[0,75,0]});};
$("openGrip").onclick=function(){action("/api/grip",{actor_id:"actor_body",command:"open"});};
$("verifyGrip").onclick=function(){action("/api/replay",{});};
$("saveButton").onclick=function(){action("/api/checkpoint",{});};
$("restoreButton").onclick=function(){action("/api/restore",{});};
$("resetButton").onclick=function(){action("/api/reset",{});};
$("resetCamera").onclick=function(){
 yaw=-.91;pitch=viewMode==="character"?0:.58;distance=46;
 pivot=[0,0,0];smoothHead=null;render();
};
$("showSensor").onclick=function(){fallback.style.display=fallback.style.display==="block"?"none":"block";$("camera").src="/api/camera?nonce="+Date.now();};

// F switches from free observer to the actual explorer's first-person view.
// The humanoid drawn while observing is a proxy for the spherical rigid body.
function switchView(){
 if(viewMode==="observer"){
  if(!latest||!latest.explorer_id){
   $("error").textContent="이 장면에는 조작 가능한 캐릭터가 없습니다. 기본 nature 장면을 사용하세요.";
   return;
  }
  viewMode="character";pitch=0.;distance=5.6;smoothHead=null;
  canvas.classList.add("character");
  document.querySelector(".stage").classList.add("characterMode");
  $("viewSwitch").textContent="F · 관찰자 시점";
  $("viewSwitch").classList.add("active");
  $("viewModeName").textContent="CHARACTER";
  $("viewLabel").textContent="· 캐릭터 1인칭";
  $("viewportHelp").textContent="클릭해 마우스 시선 고정 · Esc 해제";
  $("playHint").textContent="WASD 캐릭터 이동 · 마우스 시선 · E 밀기 · Space 점프 · F 관찰자";
  play();
 }else{
  viewMode="observer";pitch=.58;distance=46;smoothHead=null;
  if(document.pointerLockElement===canvas&&document.exitPointerLock)document.exitPointerLock();
  canvas.classList.remove("character");
  document.querySelector(".stage").classList.remove("characterMode");
  $("viewSwitch").textContent="F · 캐릭터 시점";
  $("viewSwitch").classList.remove("active");
  $("viewModeName").textContent="OBSERVER";
  $("viewLabel").textContent="· 관찰자 모드";
  $("viewportHelp").textContent="드래그: 자유 회전 · WASD: 시점 이동";
  $("playHint").textContent="재생 중에도 물체를 조작할 수 있습니다. 관찰자 이동은 월드 시간을 변경하지 않습니다.";
  resetControls();
 }
 build();render();
}
$("viewSwitch").addEventListener("click",switchView);

function movement(){
 var forward=[-Math.cos(yaw),-Math.sin(yaw)];
 var right=[forward[1],-forward[0]];   // clockwise of forward seen from +Z (D moves right)
 var x=(pressed["KeyW"]?1:0)-(pressed["KeyS"]?1:0)-stickAxis[1];
 var y=(pressed["KeyD"]?1:0)-(pressed["KeyA"]?1:0)+stickAxis[0];
 var direction=[forward[0]*x+right[0]*y,forward[1]*x+right[1]*y];
 var length=Math.hypot(direction[0],direction[1]);
 return length>1e-8?direction.map(function(v){return v/Math.max(1,length);}):[0,0];
}
// Pointer-driven virtual stick is available only on touch-capable clients.
var touchStick=$("touchStick"),touchKnob=$("touchKnob"),stickPointer=null;
function updateStick(e){
 var box=touchStick.getBoundingClientRect();
 var x=(e.clientX-(box.left+box.width/2))/(box.width*.42);
 var y=(e.clientY-(box.top+box.height/2))/(box.height*.42);
 var magnitude=Math.hypot(x,y);
 if(magnitude>1){x/=magnitude;y/=magnitude;}
 stickAxis=[x,y];
 touchKnob.style.transform="translate("+Math.round(x*36)+"px,"+Math.round(y*36)+"px)";
}
function releaseStick(e){
 if(stickPointer!==null&&(e===undefined||e.pointerId===stickPointer)){
  stickPointer=null;stickAxis=[0,0];touchKnob.style.transform="";
 }
}
// A lost window focus, hidden tab or view change must never replay
// stale locomotion or a queued jump when the user returns.
function resetControls(){
 Object.keys(pressed).forEach(function(k){pressed[k]=false;});
 jumpPending=false;
 releaseStick();
 dragging=false;
}
touchStick.addEventListener("pointerdown",function(e){
 e.preventDefault();stickPointer=e.pointerId;
 touchStick.setPointerCapture(e.pointerId);updateStick(e);
 if(paused)play();
});
touchStick.addEventListener("pointermove",function(e){
 if(e.pointerId===stickPointer){e.preventDefault();updateStick(e);}
});
touchStick.addEventListener("pointerup",releaseStick);
touchStick.addEventListener("pointercancel",releaseStick);
$("touchInteract").addEventListener("click",interact);
$("touchJump").addEventListener("click",function(){jumpPending=true;if(paused)play();});

function explorerBody(){
 if(!latest||!latest.explorer_id)return null;
 return latest.bodies.find(function(b){return b.id===latest.explorer_id;})||null;
}
function interact(){
 if(viewMode!=="character")return;
 var avatar=explorerBody();
 if(!avatar){$("error").textContent="캐릭터 물리 상태를 불러올 수 없습니다.";return;}
 var direction=[-Math.cos(yaw),-Math.sin(yaw)];
 var candidates=latest.bodies.filter(function(b){
  if(b.static||b.id===avatar.id||b.kind==="animal"||b.id==="observer")return false;
  var dx=b.position[0]-avatar.position[0],dy=b.position[1]-avatar.position[1],
      dz=b.position[2]-avatar.position[2],distance=Math.hypot(dx,dy,dz);
  return distance<avatar.radius_m+b.radius_m+1.55 &&
    distance>.001 &&
    (dx*direction[0]+dy*direction[1])/Math.max(.001,Math.hypot(dx,dy))>.47;
 }).sort(function(a,b){
  return Math.hypot.apply(null,sub(a.position,avatar.position))-
         Math.hypot.apply(null,sub(b.position,avatar.position));
 });
 if(!candidates.length){
  $("error").textContent="밀 수 있는 물체가 정면 1.6m 안에 없습니다. 가까이 이동하세요.";
  return;
 }
 action("/api/interact",{target_id:candidates[0].id,direction:direction});
}
// Browser shortcuts do not leak to forms or change the scientific time
// without an explicit physical action. Releasing keys on blur prevents drift.
window.addEventListener("keydown",function(e){
 if(e.target&&/^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName))return;
 if(["KeyW","KeyA","KeyS","KeyD","Space","KeyF","KeyE"].includes(e.code)){
  e.preventDefault();
 }
 if(e.code==="KeyF"&&!e.repeat){switchView();return;}
 if(e.code==="KeyE"&&!e.repeat){interact();return;}
 if(e.code==="Space"&&!e.repeat&&viewMode==="character"){
  jumpPending=true;
 }
 if(["KeyW","KeyA","KeyS","KeyD"].includes(e.code)){
  pressed[e.code]=true;
  if(viewMode==="character"&&paused)play();
 }
});
window.addEventListener("keyup",function(e){pressed[e.code]=false;});
window.addEventListener("blur",resetControls);
document.addEventListener("visibilitychange",function(){
 if(document.hidden)resetControls();
});
var dragging=false,start=[0,0];
canvas.addEventListener("pointerdown",function(e){
 dragging=true;start=[e.clientX,e.clientY];
 if(viewMode==="character"&&e.pointerType!=="touch"&&canvas.requestPointerLock){
  canvas.requestPointerLock();
 }else canvas.setPointerCapture(e.pointerId);
});
canvas.addEventListener("pointerup",function(){dragging=false;});
canvas.addEventListener("pointercancel",function(){dragging=false;});
function rotateFromPointer(dx,dy){
 yaw-=dx*.0044;
 pitch=Math.max(viewMode==="character"?-1.2:.07,
                Math.min(viewMode==="character"?1.2:1.48,pitch+dy*.0044));
}
canvas.addEventListener("pointermove",function(e){
 if(document.pointerLockElement===canvas||dragging){
  var dx=document.pointerLockElement===canvas?e.movementX:e.clientX-start[0];
  var dy=document.pointerLockElement===canvas?e.movementY:e.clientY-start[1];
  rotateFromPointer(dx,dy);
  start=[e.clientX,e.clientY];
 }
});
document.addEventListener("pointerlockchange",function(){
 if(document.pointerLockElement!==canvas)dragging=false;
});
canvas.addEventListener("wheel",function(e){
 e.preventDefault();
 if(viewMode==="observer")distance=Math.min(180,Math.max(4,distance*Math.exp(e.deltaY*.0009)));
},{passive:false});
async function continuousTick(seconds){
 busy=true;$("progress").style.display="block";
 try{
  var move=movement();
  if(viewMode==="character"&&latest&&latest.explorer_id){
   // Drive and tick must not both step the World in the same frame.
   // Including a zero-vector releases horizontal momentum smoothly.
   await command("/api/drive",{seconds:Math.min(.25,Math.max(.01,seconds)),
                             move:move,jump:jumpPending});
   jumpPending=false;
  }else{
   await command("/api/tick",{seconds:seconds});
  }
  await refreshScene();
 }catch(e){
  error(e);
  // A failed simulation tick is different from a failed user interaction.
  // Do not retry an invalid physical step indefinitely.
  paused=true;setStatus();
 }finally{
  // lastActionWall stays at the request START: the next request then also covers the wall time
  // this one took, so the World keeps real time instead of losing every request's duration.
  busy=false;$("progress").style.display="none";
 }
}
function updateCamera(now){
 var dt=Math.min(.05,Math.max(0,(now-frameWall)/1000));
 frameWall=now;
 var avatar=explorerBody();
 if(viewMode==="character"&&avatar){
  var head=add(local(avatar.position),[0,0,1.17]);
  if(!smoothHead)smoothHead=head.slice();
  var smoothing=1-Math.exp(-dt*11);
  for(var i=0;i<3;i++)smoothHead[i]+=(head[i]-smoothHead[i])*smoothing;
 }else{
  var move=movement();
  var speed=14*dt;
  pivot[0]=Math.min(55,Math.max(-55,pivot[0]+move[0]*speed));
  pivot[1]=Math.min(55,Math.max(-55,pivot[1]+move[1]*speed));
  if(selection&&latest){
   var selected=latest.bodies.find(function(b){return b.id===selection;});
   if(selected){
    var actual=local(selected.position),alpha=1-Math.exp(-dt*7);
    for(var i=0;i<3;i++)pivot[i]+=(actual[i]-pivot[i])*alpha;
   }
  }
 }
}
// Name tags for placeholders and landmarks, re-projected every frame with the render matrix.
function syncLabels(){
 var scenery=latest&&latest.landscape;
 var items=scenery?(scenery.stations||[]).concat(scenery.landmarks||[]):[];
 var signature=JSON.stringify(items.map(function(s){return [s.id,s.label_position];}));
 if(signature===labelSignature)return;
 labelSignature=signature;var box=$("labels");box.textContent="";labelItems=[];
 var list=$("stationList");list.textContent="";
 for(var item of items){
  var tag=document.createElement("div");tag.className="tag";
  tag.textContent=item.code+" "+item.title;
  var note=document.createElement("small");note.textContent=item.status;tag.appendChild(note);
  box.appendChild(tag);labelItems.push({el:tag,position:local(item.label_position)});
  var row=document.createElement("div"),name=document.createElement("span"),state=document.createElement("small");
  name.textContent=item.code+" · "+item.title;state.textContent="미구현";
  row.appendChild(name);row.appendChild(state);list.appendChild(row);
 }
}
function placeLabels(){
 if(!lastMatrix)return;
 var w=canvas.clientWidth,h=canvas.clientHeight,m=lastMatrix;
 for(var item of labelItems){
  var p=item.position,cx=m[0]*p[0]+m[4]*p[1]+m[8]*p[2]+m[12],cy=m[1]*p[0]+m[5]*p[1]+m[9]*p[2]+m[13],
      cw=m[3]*p[0]+m[7]*p[1]+m[11]*p[2]+m[15],far=Math.hypot.apply(null,sub(p,lastEye))>75;
  if(cw<=.1||far){item.el.style.display="none";continue;}
  var x=(cx/cw*.5+.5)*w,y=(1-(cy/cw*.5+.5))*h;
  if(x<-80||x>w+80||y<0||y>h+40){item.el.style.display="none";continue;}
  item.el.style.display="block";item.el.style.left=x.toFixed(1)+"px";item.el.style.top=y.toFixed(1)+"px";
 }
}
// Achieved simulated seconds per wall second over the last ~3 s of playback (target = chosen speed).
function noteRate(){
 if(!latest)return;
 var now=performance.now();rateSamples.push([now,latest.time_s]);
 while(rateSamples.length>2&&now-rateSamples[0][0]>3000)rateSamples.shift();
 if(!paused&&rateSamples.length>2){
  var a=rateSamples[0],b=rateSamples[rateSamples.length-1],rate=(b[1]-a[1])/Math.max(.001,(b[0]-a[0])/1000);
  $("runStatus").textContent="재생 중 · 실시간 "+rate.toFixed(2)+"×";
 }
}
function loop(now){
 updateCamera(now);
 // Render at display cadence even though authenticated physics commits
 // arrive at a slower rate: camera motion is no longer tied to HTTP latency.
 render();
 placeLabels();
 if(!paused&&!busy&&!refreshing&&now-lastActionWall>40){
  // Simulated seconds = wall seconds since the previous request started x speed, capped at 0.25 s
  // per request; a World slower than that falls behind and the status shows the achieved rate.
  var seconds=Math.min(.25,Math.max(.01,((now-lastActionWall)/1000)*Number($("speed").value)));
  lastActionWall=now;continuousTick(seconds);
 }
 requestAnimationFrame(loop);
}
try{initGL();}catch(e){fallback.style.display="block";gl=null;$("error").textContent="WebGL 초기화 오류: "+String(e);}
setStatus();refreshScene();requestAnimationFrame(loop);
})();
</script></body></html>'''
