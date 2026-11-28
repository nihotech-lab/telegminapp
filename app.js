const tg = window.Telegram?.WebApp;
const state = {token:localStorage.getItem("niho_token")||"", me:null, quiz:null, adEvent:null, adsgramController:null, adsgramBlockId:null};
const $ = id => document.getElementById(id);
const api = async (path, options={}) => {
  const headers={"Content-Type":"application/json",...(state.token?{Authorization:`Bearer ${state.token}`}:{}) ,...(options.headers||{})};
  const res=await fetch(path,{...options,headers});
  const data=await res.json().catch(()=>({detail:"Server error"}));
  if(!res.ok) throw new Error(data.detail||"Request failed");
  return data;
};
function toast(msg){const el=$("toast");el.textContent=msg;el.classList.add("show");setTimeout(()=>el.classList.remove("show"),2600)}
function showPage(id){
  document.querySelectorAll(".page").forEach(p=>p.classList.toggle("active",p.id===id));
  document.querySelectorAll(".bottom-nav button").forEach(b=>b.classList.toggle("selected",b.dataset.page===id));
  tg?.BackButton?.hide();
  if(id==="leaderboard") loadLeaderboard();
  if(id==="wallet") refreshData();
}
async function authenticate(){
  tg?.ready();tg?.expand();
  const initData=tg?.initData||"";
  if(initData){
    const data=await api("/api/auth/telegram",{method:"POST",body:JSON.stringify({init_data:initData})});
    state.token=data.access_token;localStorage.setItem("niho_token",state.token);
  }else if(!state.token){
    // Local-only development login; server must explicitly enable it.
    try{
      const data=await api("/api/auth/dev",{method:"POST",body:JSON.stringify({username:"Local Player"})});
      state.token=data.access_token;localStorage.setItem("niho_token",state.token);
      toast("Local demo session");
    }catch(e){$("welcome").textContent="Open this app inside Telegram to sign in";}
  }
  if(state.token) await refreshData();
}
async function refreshData(){
  try{
    state.me=await api("/api/me");
    const u=state.me, name=u.first_name||"Player", initial=name[0].toUpperCase();
    $("welcome").textContent=`Welcome, ${name}`;
    $("avatar").textContent=initial;$("profileAvatar").textContent=initial;
    $("profileName").textContent=name;$("profileUsername").textContent=u.username?("@"+u.username):"Telegram player";
    $("points").textContent=u.points;$("walletPoints").textContent=u.points+" ⭐";
    $("profilePoints").textContent=u.points;$("gamesPlayed").textContent=u.games_played;
    $("withdrawals").innerHTML=(u.withdrawals||[]).length?u.withdrawals.map(w=>`<div class="history-row"><span>Request #${w.id}<br><small>${escapeHtml(w.reward_note)} · ${new Date(w.created_at).toLocaleString()}</small></span><b>${w.points} ⭐<br><small>${escapeHtml(w.status.toUpperCase())}</small></b></div>`).join(""):'<p class="muted">No requests yet.</p>';
    $("history").innerHTML=u.transactions.length?u.transactions.map(t=>`<div class="history-row"><span>${escapeHtml(t.description)}<br><small>${new Date(t.created_at).toLocaleString()}</small></span><b class="${t.amount>0?"positive":""}">${t.amount>0?"+":""}${t.amount} ⭐</b></div>`).join(""):'<p class="muted">No transactions yet.</p>';
  }catch(e){if(e.message.includes("session")){localStorage.removeItem("niho_token");state.token="";}toast(e.message)}
}
function escapeHtml(s){return String(s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))}
async function startQuiz(){
  showPage("game");$("gameTitle").textContent="⚡ Quick Quiz";$("gameArea").innerHTML="<p>Loading question...</p>";
  try{
    state.quiz=await api("/api/games/quiz/start",{method:"POST"});
    $("gameArea").innerHTML=`<p class="muted">Answer correctly to earn ${state.quiz.reward_points} points.</p><h2>${escapeHtml(state.quiz.question)}</h2><input id="quizAnswer" inputmode="numeric" placeholder="Your answer"><button class="primary full" onclick="submitQuiz()">Submit answer</button><p id="quizResult" class="muted"></p>`;
  }catch(e){$("gameArea").textContent=e.message}
}
async function submitQuiz(){
  const answer=$("quizAnswer").value;
  if(!answer.trim())return toast("Enter your answer");
  try{
    const result=await api("/api/games/quiz/submit",{method:"POST",body:JSON.stringify({challenge_id:state.quiz.challenge_id,answer})});
    $("quizResult").textContent=result.message;
    if(result.correct){toast(`+${result.points_awarded} points!`);await refreshData();}
    $("gameArea").querySelector("button").disabled=true;
  }catch(e){toast(e.message)}
}
let memory={cards:[],first:null,lock:false,matches:0};
function startMemory(){
  showPage("game");$("gameTitle").textContent="🧠 Memory Match";
  const icons=["🍋","🍇","🍒","🥝","🍋","🍇","🍒","🥝"];
  memory={cards:icons.sort(()=>Math.random()-.5),first:null,lock:false,matches:0};
  $("gameArea").innerHTML='<p class="muted">Match all 4 pairs. Practice game — no points awarded.</p><div class="memory-grid">'+memory.cards.map((x,i)=>`<button id="m${i}" onclick="flipMemory(${i})">?</button>`).join("")+'</div><p id="memoryStatus" class="muted">Find the matching pairs!</p>';
}
function flipMemory(i){
  if(memory.lock||$("m"+i).classList.contains("matched")||$("m"+i).textContent!=="?")return;
  const el=$("m"+i);el.textContent=memory.cards[i];
  if(memory.first===null){memory.first=i;return;}
  const first=memory.first;memory.first=null;
  if(memory.cards[first]===memory.cards[i]){
    [$("m"+first),el].forEach(x=>x.classList.add("matched"));memory.matches++;
    if(memory.matches===4)$("memoryStatus").textContent="🎉 You matched every pair!";
  }else{
    memory.lock=true;setTimeout(()=>{$("m"+first).textContent="?";el.textContent="?";memory.lock=false},650);
  }
}
let snakeTimer=null,snake={x:8,y:8,dx:1,dy:0,food:{x:3,y:4},body:[],score:0,alive:false};
function startSnake(){
  showPage("game");$("gameTitle").textContent="🐍 Snake Game";
  $("gameArea").innerHTML='<p class="muted">Use arrow buttons or keyboard. Practice mode — no points awarded.</p><canvas id="snakeCanvas" class="snake-canvas" width="320" height="320"></canvas><p id="snakeScore">Score: 0</p><div class="controls"><span></span><button onclick="turnSnake(0,-1)">⬆️</button><span></span><button onclick="turnSnake(-1,0)">⬅️</button><button onclick="turnSnake(0,1)">⬇️</button><button onclick="turnSnake(1,0)">➡️</button></div><button class="primary" onclick="startSnake()">Restart</button>';
  clearInterval(snakeTimer);snake={x:8,y:8,dx:1,dy:0,food:{x:4,y:5},body:[],score:0,alive:true};drawSnake();
  snakeTimer=setInterval(tickSnake,140);
}
function turnSnake(dx,dy){if(dx===-snake.dx&&dy===-snake.dy)return;snake.dx=dx;snake.dy=dy}
function tickSnake(){
  if(!snake.alive)return;
  snake.body.unshift({x:snake.x,y:snake.y});snake.x+=snake.dx;snake.y+=snake.dy;
  if(snake.x<0||snake.y<0||snake.x>=16||snake.y>=16||snake.body.slice(1).some(p=>p.x===snake.x&&p.y===snake.y)){snake.alive=false;clearInterval(snakeTimer);$("snakeScore").textContent=`Game over • Score: ${snake.score}`;return}
  if(snake.x===snake.food.x&&snake.y===snake.food.y){snake.score++;snake.food={x:Math.floor(Math.random()*16),y:Math.floor(Math.random()*16)};$("snakeScore").textContent=`Score: ${snake.score}`}
  else snake.body.pop();
  drawSnake();
}
function drawSnake(){
  const c=$("snakeCanvas");if(!c)return;const ctx=c.getContext("2d"),s=20;
  ctx.fillStyle="#090e19";ctx.fillRect(0,0,320,320);
  ctx.fillStyle="#8b5cf6";snake.body.forEach(p=>ctx.fillRect(p.x*s+1,p.y*s+1,18,18));
  ctx.fillStyle="#06b6d4";ctx.fillRect(snake.x*s+1,snake.y*s+1,18,18);
  ctx.fillStyle="#f59e0b";ctx.fillRect(snake.food.x*s+3,snake.food.y*s+3,14,14);
}
document.addEventListener("keydown",e=>{const map={ArrowUp:[0,-1],ArrowDown:[0,1],ArrowLeft:[-1,0],ArrowRight:[1,0]};if(map[e.key]&&$("game").classList.contains("active")){e.preventDefault();turnSnake(...map[e.key])}});
async function waitForAdReward(eventId, timeoutMs=30000){
  const started=Date.now();
  while(Date.now()-started<timeoutMs){
    const result=await api(`/api/ads/status/${encodeURIComponent(eventId)}`);
    if(result.status==="completed") return true;
    if(["cancelled","expired"].includes(result.status)) return false;
    await new Promise(resolve=>setTimeout(resolve,1500));
  }
  return false;
}
async function watchAd(){
  if(!tg?.initData){toast("Open NIHO GAMES inside Telegram to watch AdsGram videos");return}
  const btn=$("watchBtn"),status=$("adStatus");
  btn.disabled=true;status.textContent="Preparing your rewarded video...";
  let eventId=null, adFinished=false;
  try{
    const cfg=await api("/api/config");
    if(!window.Adsgram) throw new Error("AdsGram SDK did not load. Refresh the Mini App.");
    if(!cfg.adsgram_block_id) throw new Error("AdsGram Block ID is missing in Render environment variables.");
    $("adRewardAmount").textContent=`+${cfg.adsgram_reward_points||10} ⭐`;
    const pending=await api("/api/ads/start",{method:"POST"});
    eventId=pending.ad_event_id;state.adEvent=eventId;
    if(!state.adsgramController||state.adsgramBlockId!==cfg.adsgram_block_id){
      state.adsgramController=window.Adsgram.init({blockId:cfg.adsgram_block_id});
      state.adsgramBlockId=cfg.adsgram_block_id;
    }
    status.textContent="Video is loading. Please watch until the end.";
    const result=await state.adsgramController.show();
    if(!result?.done||result?.error) throw new Error("The video was not completed. No points were awarded.");
    adFinished=true;
    status.textContent="Video completed. Verifying your reward with the server...";
    const verified=await waitForAdReward(eventId);
    if(verified){
      status.textContent=`Verified! +${cfg.adsgram_reward_points||10} points added to your wallet.`;
      toast("Reward verified! Points added.");
      await refreshData();
    }else{
      status.textContent="Video completed, but the server callback has not arrived yet. Your reward is still pending; refresh shortly.";
      toast("Reward is waiting for AdsGram server confirmation.");
    }
  }catch(e){
    if(eventId&&!adFinished){try{await api(`/api/ads/cancel/${encodeURIComponent(eventId)}`,{method:"POST"})}catch(_){}}
    status.textContent=e?.message||"Unable to show the advertisement.";
    toast(status.textContent);
  }finally{
    btn.disabled=false;state.adEvent=null;
    if(adFinished) setTimeout(refreshData,2500);
  }
}

async function claimDaily(){try{const r=await api("/api/daily/claim",{method:"POST"});toast(r.message+" +3 ⭐");await refreshData()}catch(e){toast(e.message)}}
async function requestWithdrawal(){const points=Number($("redeemPoints").value);const note=$("redeemNote").value.trim();if(!Number.isInteger(points)||points<100){toast("Minimum redemption is 100 points");return}try{const q=new URLSearchParams({points:String(points),reward_note:note||"Points redemption"});const r=await api("/api/withdrawals?"+q,{method:"POST"});$("redeemStatus").textContent=r.message;$("redeemPoints").value="";$("redeemNote").value="";toast("Redemption request submitted");await refreshData()}catch(e){$("redeemStatus").textContent=e.message;toast(e.message)}}
function startPuzzle(){showPage("game");$("gameTitle").textContent="🧩 Number Puzzle";let a=[1,2,3,4,5,6,7,8,0];const solved=[1,2,3,4,5,6,7,8,0];let prev=-1;for(let n=0;n<100;n++){const z=a.indexOf(0),opts=[z-3,z+3,...(z%3?[z-1]:[]),...(z%3<2?[z+1]:[])].filter(i=>i>=0&&i<9&&Math.abs((i%3)-(z%3))+Math.abs(Math.floor(i/3)-Math.floor(z/3))===1&&i!==prev);const pick=opts[Math.floor(Math.random()*opts.length)];prev=z;[a[z],a[pick]]=[a[pick],a[z]]}function draw(){ $("gameArea").innerHTML='<p class="muted">Arrange numbers from 1 to 8. Practice mode — no points awarded.</p><div class="memory-grid">'+a.map((v,i)=>`<button style="visibility:${v?"visible":"hidden"}" onclick="movePuzzle(${i})">${v||""}</button>`).join("")+'</div><p class="muted" id="puzzleStatus">Tap a tile next to the empty space.</p><button onclick="startPuzzle()">Shuffle / Restart</button>';window.movePuzzle=(i)=>{const z=a.indexOf(0);if(Math.abs((i%3)-(z%3))+Math.abs(Math.floor(i/3)-Math.floor(z/3))!==1)return;[a[i],a[z]]=[a[z],a[i]];draw();if(a.every((v,k)=>v===solved[k]))$("puzzleStatus").textContent="🎉 Puzzle solved!"}}draw()}
async function loadLeaderboard(){
  try{const rows=await api("/api/leaderboard");$("leaderRows").innerHTML=rows.map(r=>`<div class="history-row"><span>${r.rank}. ${escapeHtml(r.name)}</span><b>${r.points} ⭐</b></div>`).join("")||"No players yet"}
  catch(e){$("leaderRows").textContent=e.message}
}
if(tg?.BackButton){tg.BackButton.onClick(()=>showPage("home"))}
authenticate().catch(e=>toast(e.message));
