// Socialinė dalis, klubai, paieška ir statistika. Naudoja API, headers(), notify() iš app.js
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmtDate = d => new Date(d.endsWith("Z") || d.includes("+") ? d : d + "Z").toLocaleString("lt-LT", { dateStyle: "short", timeStyle: "short" });
let myFollowing = [];
const card = "bg-white p-4 rounded-2xl shadow-sm border border-slate-100";
const btn = "px-3 py-1.5 rounded-lg text-xs font-medium";
const GRADS = ["from-indigo-500 to-violet-500", "from-emerald-500 to-teal-500", "from-rose-500 to-orange-400", "from-sky-500 to-indigo-500", "from-fuchsia-500 to-pink-500"];
const avatar = name => { const n = String(name || "?"); const i = [...n].reduce((a, c) => a + c.charCodeAt(0), 0) % GRADS.length;
  return `<span class="avatar bg-gradient-to-br ${GRADS[i]}">${esc(n.split(" ").map(w => w[0]).slice(0, 2).join("").toUpperCase())}</span>`; };
const empty = (icon, text) => `<div class="text-center py-10 text-slate-400"><div class="text-4xl mb-2">${icon}</div><p class="text-sm">${text}</p></div>`;

async function apiJson(path, opts = {}) {
  const res = await fetch(`${API}${path}`, { ...opts, headers: headers() });
  if (res.status === 401) { logout(); throw new Error("Sesija baigėsi"); }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const d = data.detail;
    throw new Error(Array.isArray(d) ? d.map(x => x.msg).join("; ") : d || "Klaida");
  }
  return data;
}
const act = async (fn, okMsg) => { try { await fn(); if (okMsg) notify(okMsg); } catch (e) { notify(e.message, false); } };

// Papildome showTab: užkraunam duomenis atidarant skirtuką
const _showTab = showTab;
showTab = function (name) {
  _showTab(name);
  document.querySelectorAll(".mnav-btn").forEach(b => b.classList.toggle("active", b.dataset.mtab === name));
  window.scrollTo({ top: 0, behavior: "smooth" });
  if (name === "community") loadCommunity();
  if (name === "gyms") loadGyms();
  if (name === "search") onSearchType();
  if (name === "stats") loadStats();
};

// ---------- BENDRUOMENĖ ----------
const wkBlock = w => `<ul class="text-sm text-slate-600">${w.exercises.map(e => `<li>${esc(e.exercise_name)}: ${e.sets.map(s => `${s.reps}×${s.weight_kg}kg`).join(", ")}</li>`).join("")}</ul>`;

async function loadCommunity() {
  await act(async () => {
    const me = await apiJson("/social/me");
    myFollowing = me.following;
    socialInfo.textContent = `Seki: ${me.following_count} · Tave seka: ${me.followers_count}`;
    const [feed, mine] = await Promise.all([apiJson("/feed"), apiJson("/workouts")]);
    postWorkout.innerHTML = `<option value="">Be treniruotės</option>` + mine.slice(0, 15).map(w =>
      `<option value="${w.id}">${esc(w.title)} · ${new Date(w.date.endsWith("Z") ? w.date : w.date + "Z").toLocaleDateString("lt-LT")}</option>`).join("");
    feedList.innerHTML = feed.map(it => {
      const isPost = it.type === "post";
      return `
      <div class="${card} space-y-2">
        <div class="flex justify-between items-start gap-3">
          <div class="flex items-center gap-3">${avatar(it.author)}<div>
            <div class="font-bold leading-tight">${isPost ? esc(it.author) : esc(it.title)}</div>
            <div class="text-xs text-slate-500">${isPost ? "Įrašas" : `Treniruotė · ${esc(it.author)}${it.is_mine ? " (tu)" : ""}`} · ${fmtDate(it.date)}${isPost ? "" : ` · ${it.duration_min} min`}</div></div></div>
          <div class="flex gap-2 flex-shrink-0">
            <button onclick="toggleLike('${it.type}','${it.id}', ${it.liked_by_me})" class="${btn} ${it.liked_by_me ? "bg-rose-100 text-rose-600" : "bg-slate-100 text-slate-600"}">♥ ${it.likes}</button>
            <button onclick="toggleComments('${it.type}','${it.id}')" class="${btn} bg-slate-100 text-slate-600">💬 ${it.comments}</button>
            ${isPost && it.is_mine ? `<button onclick="deletePost('${it.id}')" class="${btn} bg-slate-100 text-slate-500" title="Ištrinti">🗑</button>` : ""}
          </div>
        </div>
        ${isPost ? `<p class="text-sm whitespace-pre-line">${esc(it.text)}</p>
          ${it.workout ? `<div class="bg-slate-50 rounded-xl p-3 border border-slate-100"><div class="text-xs font-semibold text-indigo-600 mb-1">🏋️ ${esc(it.workout.title)} · ${it.workout.duration_min} min</div>${wkBlock(it.workout)}</div>` : ""}`
          : wkBlock(it)}
        <div id="cm-${it.id}" class="hidden space-y-2 border-t pt-2"></div>
      </div>`;
    }).join("") || empty("👥", "Srautas tuščias. Parašyk pirmą įrašą arba pasekk sportininkus.");
  });
}

const createPost = () => act(async () => {
  if (!postText.value.trim()) throw new Error("Įrašas negali būti tuščias");
  await apiJson("/posts", { method: "POST", body: JSON.stringify({ text: postText.value, workout_id: postWorkout.value || null }) });
  postText.value = ""; postWorkout.value = ""; loadCommunity();
}, "Įrašas paskelbtas");
const deletePost = id => { if (confirm("Ištrinti įrašą?")) act(async () => { await apiJson(`/posts/${id}`, { method: "DELETE" }); loadCommunity(); }, "Įrašas ištrintas"); };

async function searchUsers() {
  if (!userQ.value.trim()) return;
  await act(async () => {
    const rows = await apiJson(`/search/users?q=${encodeURIComponent(userQ.value)}`);
    userResults.innerHTML = rows.map(u => `
      <li class="flex justify-between items-center bg-slate-50 p-2 rounded-xl"><span class="flex items-center gap-2">${avatar(u.name)}${esc(u.name)}</span>
        ${myFollowing.includes(u.id)
          ? `<button onclick="unfollowUser('${u.id}')" class="${btn} bg-slate-200">Nebesekti</button>`
          : `<button onclick="followUser('${u.id}')" class="${btn} bg-indigo-600 text-white">Sekti</button>`}</li>`).join("") || "<li class='text-slate-400'>Nieko nerasta</li>";
  });
}
const followUser = id => act(async () => { await apiJson(`/users/${id}/follow`, { method: "POST" }); await loadCommunity(); searchUsers(); }, "Dabar seki šį sportininką");
const unfollowUser = id => act(async () => { await apiJson(`/users/${id}/follow`, { method: "DELETE" }); await loadCommunity(); searchUsers(); });
const kindPath = type => (type === "post" ? "posts" : "workouts");
const toggleLike = (type, id, liked) => act(async () => { await apiJson(`/${kindPath(type)}/${id}/like`, { method: liked ? "DELETE" : "POST" }); loadCommunity(); });

async function toggleComments(type, id) {
  const box = document.getElementById(`cm-${id}`);
  if (!box.classList.contains("hidden")) return box.classList.add("hidden");
  await act(async () => {
    const list = await apiJson(`/${kindPath(type)}/${id}/comments`);
    box.innerHTML = list.map(c => `<div class="text-sm"><b>${esc(c.user_name)}:</b> ${esc(c.text)}</div>`).join("") + `
      <div class="flex gap-2"><input id="ci-${id}" placeholder="Komentaras..." onkeydown="if(event.key==='Enter')sendComment('${type}','${id}')" class="flex-1 border border-slate-200 p-2 rounded-lg text-sm" />
      <button onclick="sendComment('${type}','${id}')" class="${btn} bg-indigo-600 text-white">Siųsti</button></div>`;
    box.classList.remove("hidden");
  });
}
const sendComment = (type, id) => act(async () => {
  const input = document.getElementById(`ci-${id}`);
  await apiJson(`/${kindPath(type)}/${id}/comments`, { method: "POST", body: JSON.stringify({ text: input.value }) });
  await loadCommunity(); toggleComments(type, id);
}, "Komentaras pridėtas");

// ---------- KLUBAI ----------
async function loadGyms() {
  await act(async () => {
    const [gyms, classes] = await Promise.all([apiJson("/gyms"), apiJson("/classes")]);
    gymList.innerHTML = gyms.map(g => `
      <div class="${card} flex justify-between items-center gap-3">
        <div><div class="font-bold">🏢 ${esc(g.name)} ${g.is_mine ? '<span class="text-xs bg-emerald-100 text-emerald-700 px-2 py-0.5 rounded-full">mano klubas</span>' : ""}</div>
          <div class="text-xs text-slate-500">${esc(g.city)}, ${esc(g.address)} · ${esc(g.opening_hours)} · ${g.members} nariai</div>
          <div class="text-xs text-slate-500">Įranga: ${esc((g.equipment || []).join(", ") || "-")} · ${(g.membership_types || []).map(m => `${esc(m.name)} ${m.price_eur}€`).join(", ")}</div></div>
        ${g.is_mine ? "" : `<button onclick="joinGym('${g.id}')" class="${btn} bg-indigo-600 text-white">Rinktis</button>`}
      </div>`).join("") || empty("🏢", "Klubų dar nėra. Sukurk pirmą!");
    cGym.innerHTML = gyms.filter(g => g.is_owner).map(g => `<option value="${g.id}">${esc(g.name)}</option>`).join("") || "<option value=''>(neturi klubo)</option>";
    classList.innerHTML = classes.map(c => `
      <div class="${card} flex justify-between items-center gap-3">
        <div><div class="font-bold">${esc(c.title)} <span class="text-slate-400 font-normal">· ${esc(c.gym_name)}</span></div>
          <div class="text-xs text-slate-500">${fmtDate(c.starts_at)} · ${esc(c.trainer)}</div>
          <div class="text-sm mt-1">Laisvų vietų: <b class="${c.free_spots === 0 ? "text-rose-600" : "text-emerald-600"}">${c.free_spots}</b> / ${c.capacity}</div></div>
        ${c.signed_up
          ? `<button onclick="cancelClass('${c.id}')" class="${btn} bg-slate-200">Atšaukti</button>`
          : `<button onclick="signupClass('${c.id}')" class="${btn} bg-indigo-600 text-white">Registruotis</button>`}
      </div>`).join("") || empty("📅", "Artimiausių grupinių treniruočių nėra.");
  });
}
const joinGym = id => act(async () => { await apiJson(`/gyms/${id}/join`, { method: "POST" }); loadGyms(); }, "Klubas pasirinktas");
const signupClass = id => act(async () => { await apiJson(`/classes/${id}/signup`, { method: "POST" }); loadGyms(); }, "Užsiregistravai!");
const cancelClass = id => act(async () => { await apiJson(`/classes/${id}/signup`, { method: "DELETE" }); loadGyms(); }, "Registracija atšaukta");
const createGym = () => act(async () => {
  await apiJson("/gyms", { method: "POST", body: JSON.stringify({
    name: gName.value, city: gCity.value, address: gAddr.value,
    equipment: gEquip.value.split(",").map(x => x.trim()).filter(Boolean),
    membership_types: [{ name: "Mėnesio", price_eur: 35 }] }) });
  gName.value = gCity.value = gAddr.value = gEquip.value = ""; loadGyms();
}, "Klubas sukurtas");
const createClass = () => act(async () => {
  if (!cGym.value) throw new Error("Pirmiausia sukurk klubą");
  await apiJson(`/gyms/${cGym.value}/classes`, { method: "POST", body: JSON.stringify({
    title: cTitle.value, starts_at: new Date(cStart.value).toISOString(), capacity: +cCap.value }) });
  cTitle.value = cStart.value = cCap.value = ""; loadGyms();
}, "Grupinė treniruotė paskelbta");

// ---------- PAIEŠKA (Elasticsearch) ----------
const SEARCH_FILTERS = {
  exercises: [["category", "Kategorija (pvz. Jėga)"], ["muscle_group", "Raumenų grupė (pvz. Krūtinė)"]],
  gyms: [["city", "Miestas"], ["equipment", "Įranga"]],
  users: [],
};
function onSearchType() {
  const f = SEARCH_FILTERS[sType.value];
  [sF1, sF2].forEach((el, i) => { el.classList.toggle("hidden", !f[i]); el.placeholder = f[i] ? f[i][1] : ""; el.value = ""; });
  searchResults.innerHTML = "";
}
async function runSearch() {
  const type = sType.value, p = new URLSearchParams();
  if (sQ.value.trim()) p.set("q", sQ.value.trim());
  SEARCH_FILTERS[type].forEach(([key], i) => { const v = [sF1, sF2][i].value.trim(); if (v) p.set(key, v); });
  if (type !== "gyms" && !p.has("q")) return notify("Įvesk paieškos frazę", false);
  await act(async () => {
    const rows = await apiJson(`/search/${type}?${p}`);
    searchResults.innerHTML = rows.map(r => `<div class="${card}"><div class="font-bold">${esc(r.name)}</div>
      <div class="text-xs text-slate-500">${esc(r.description || r.address || "")} ${r.city ? "· " + esc(r.city) : ""}</div>
      <div class="text-xs mt-1 text-indigo-600">${esc(r.category || "")} ${esc(r.muscle_group || "")} ${esc((r.equipment || []).join(", "))}</div>
      ${type === "users" ? `<button onclick="followUser('${r.id}')" class="${btn} bg-indigo-600 text-white mt-2">Sekti</button>` : ""}</div>`).join("")
      || empty("🔎", "Nieko nerasta. Pabandyk kitą frazę.");
  });
}

// ---------- STATISTIKA (Redis kešas) ----------
const srcBadge = s => `<span class="text-[10px] px-2 py-0.5 rounded-full whitespace-nowrap h-fit ${s === "redis_cache" ? "bg-emerald-100 text-emerald-700" : "bg-amber-100 text-amber-700"}">${s === "redis_cache" ? "Redis kešas" : "MongoDB"}</span>`;
const bars = (rows, label, value, unit) => {
  const max = Math.max(1, ...rows.map(r => r[value]));
  return rows.map(r => `<div class="flex items-center gap-2 text-xs my-1"><span class="w-28 truncate">${esc(r[label])}</span>
    <div class="flex-1 bg-slate-100 rounded h-3"><div class="bar-fill h-3 rounded" style="width:${r[value] / max * 100}%"></div></div>
    <span class="w-16 text-right">${Math.round(r[value])} ${unit}</span></div>`).join("") || "<p class='text-xs text-slate-400'>Nėra duomenų</p>";
};
async function loadStats() {
  await act(async () => {
    const [w, m, g, c, a, t] = await Promise.all(["weekly", "muscles", "popular-gyms", "popular-classes", "active-users", "top-workouts"].map(p => apiJson(`/stats/${p}`)));
    const panel = (title, src, body) => `<div class="${card}"><div class="flex justify-between items-start gap-2 mb-2"><h3 class="font-bold">${title}</h3>${srcBadge(src)}</div>${body}</div>`;
    statsPanels.innerHTML =
      panel("Pakeltas svoris per savaitę", w.source, bars(w.data, "week", "volume_kg", "kg")) +
      panel("Treniruotės per savaitę", w.source, bars(w.data, "week", "workouts", "tren.")) +
      panel("Dažniausiai treniruojamos raumenų grupės", m.source, bars(m.data, "muscle_group", "sets", "serijų")) +
      panel("Populiariausi klubai", g.source, bars(g.data, "gym", "members", "narių")) +
      panel("Populiariausios grupinės", c.source, bars(c.data, "class", "signups", "reg.")) +
      panel("Aktyviausi vartotojai (30 d.)", a.source, bars(a.data, "user", "workouts", "tren.")) +
      panel("Daugiausia patiktukų", t.source, bars(t.data.map(x => ({ ...x, name: `${x.title} (${x.author})` })), "name", "likes", "♥"));
  });
}
