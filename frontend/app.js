let API_BASE = localStorage.getItem("quant_api_base") || "";
let currentStrategy = "short";
let latest = null;
const $ = id => document.getElementById(id);
const fmt = v => v === null || v === undefined ? "—" : (typeof v === "number" ? (Number.isInteger(v)?v:v.toFixed(2)) : v);
function setConnection(ok, msg){$("connection").textContent=msg;$("connection").className="pill "+(ok?"online":"offline");}
function strategyLabel(s){return ({short:"短線候選",medium:"中線候選",long:"長線候選",watch:"自選股"})[s];}
function renderList(){
  const rows = (latest?.rankings?.[currentStrategy] || []).length ? latest.rankings[currentStrategy] : (currentStrategy === "watch" ? [] : (latest?.all_candidates || []));
  $("listTitle").textContent=(latest?.all_candidates?.length && !(latest?.rankings?.[currentStrategy]||[]).length && currentStrategy!=="watch") ? "B 技術觀察名單（非六因子排名）" : strategyLabel(currentStrategy);
  $("listSubtitle").textContent=({short:"3–10 個交易日｜B25 M25 D10 E20 S10 R10",medium:"1–3 個月｜B25 M15 D25 E15 S10 R10",long:"6–12 個月｜B15 M10 D40 E10 S15 R10",watch:"本機觀察清單"})[currentStrategy];
  $("count").textContent=rows.length+" 檔";
  if(!rows.length){$("stockList").innerHTML='<div class="empty">目前沒有符合資料完整度及篩選條件的股票。這不代表市場沒有機會。</div>';return;}
  $("stockList").innerHTML=rows.map(x=>`<button class="stock-card" data-code="${x.stock_id}">
    <div class="stock-top"><div><span class="stock-name">${x.stock_name||"未命名"}</span><span class="stock-code">${x.stock_id}</span></div><div class="score">${x.score === null || x.score === undefined ? "B "+fmt(x.factors?.B) : fmt(x.score)}</div></div>
    <div class="stock-meta"><span>收盤 ${fmt(x.close)}</span><span>完整度 ${fmt(x.completeness)}%</span><span class="signal gray">${x.signal||"觀察"}</span></div>
    <div class="factor-line">${["B","M","D","E","S","R"].map(k=>`<span class="factor">${k} ${fmt(x.factors?.[k])}</span>`).join("")}</div>
  </button>`).join("");
  document.querySelectorAll(".stock-card").forEach(el=>el.addEventListener("click",()=>showDetail(el.dataset.code)));
}
function showDetail(code){
 const x=(latest?.all_candidates||[]).find(z=>z.stock_id===code);
 if(!x)return;
 $("detail").classList.remove("hidden");$("detailTitle").textContent=`${x.stock_name||""} ${code}`;
 $("detailBody").innerHTML=`<div class="detail-grid">
 <div><span>綜合分數</span><b>${fmt(x.score)}</b></div><div><span>最新收盤</span><b>${fmt(x.close)}</b></div><div><span>資料完整度</span><b>${fmt(x.completeness)}%</b></div>
 <div><span>建議進場</span><b>待計算</b></div><div><span>停損</span><b>待計算</b></div><div><span>風險報酬比</span><b>待計算</b></div></div>
 <div class="factor-line">${["B","M","D","E","S","R"].map(k=>`<span class="factor">${k}：${fmt(x.factors?.[k])}</span>`).join("")}</div>
 <p class="note">目前版本只會顯示已取得且可計算的因子。尚未接通或資料不足的因子不會填入 0 分；本股票不會因此被標示為正式買進訊號。</p>
 <p class="muted">資料日期：${x.as_of||"—"}｜資料來源：${x.source||"FinMind API"}</p>`;
 $("detail").scrollIntoView({behavior:"smooth",block:"start"});
}
async function refresh(){
 $("marketStatus").textContent="連線中…";$("apiStatus").textContent="檢查中";
 try{
   if(!API_BASE){throw new Error("尚未設定後端網址。請在 app.js 設定 API_BASE，或部署後端後重新產生前端設定。");}
   const health=await fetch(API_BASE.replace(/\/$/,"")+"/api/health").then(r=>{if(!r.ok)throw new Error("後端連線失敗");return r.json()});
   $("apiStatus").textContent=health.finmind_configured?"已設定 Token":"缺少 Token";
   const data=await fetch(API_BASE.replace(/\/$/,"")+"/api/scan").then(r=>{if(!r.ok)throw new Error("掃描失敗");return r.json()});
   latest=data;setConnection(true,"API 已連線");
   $("marketStatus").textContent=data.status||"已更新";$("asOf").textContent=data.as_of||"—";
   $("universeCount").textContent=fmt(data.universe_count);$("regime").textContent=data.regime||"資料不足";
   $("marketNote").textContent=data.note||"資料已更新。請檢視各因子完整度。";
   renderList();
 }catch(e){setConnection(false,"尚未連線");$("marketStatus").textContent="無法取得資料";$("apiStatus").textContent="未連線";$("marketNote").textContent=e.message; if(!latest)renderList();}
}
document.querySelectorAll(".tab").forEach(b=>b.addEventListener("click",()=>{document.querySelectorAll(".tab").forEach(x=>x.classList.remove("active"));b.classList.add("active");currentStrategy=b.dataset.strategy;renderList();}));
$("refresh").addEventListener("click",refresh);$("closeDetail").addEventListener("click",()=>$("detail").classList.add("hidden"));
$("apiUrl").value = API_BASE;
$("saveApi").addEventListener("click",()=>{API_BASE=$("apiUrl").value.trim().replace(/\/$/,"");localStorage.setItem("quant_api_base",API_BASE);refresh();});
if("serviceWorker" in navigator)window.addEventListener("load",()=>navigator.serviceWorker.register("./sw.js").catch(()=>{}));
refresh();
