// Socialinė dalis, klubai, paieška ir statistika. Naudoja API, headers(), notify() iš app.js
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmtDate = d => new Date(d.endsWith("Z") || d.includes("+") ? d : d + "Z").toLocaleString("lt-LT", { dateStyle: "short", timeStyle: "short" });
let myFollowing = [];
let popularUsersActive = false;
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
            <div class="text-xs text-slate-500">${isPost ? "Įrašas" : `Treniruotė · ${esc(it.author)}${it.is_mine ? " (tu)" : ""}`} · ${fmtDate(it.date)}${isPost ? "" : ` · ${Number(it.duration_min).toString()} min`}</div></div></div>
          <div class="flex gap-2 flex-shrink-0">
            <button onclick="toggleLike('${it.type}','${it.id}', ${it.liked_by_me})" class="${btn} ${it.liked_by_me ? "bg-rose-100 text-rose-600" : "bg-slate-100 text-slate-600"}">♥ ${it.likes}</button>
            <button onclick="toggleComments('${it.type}','${it.id}')" class="${btn} bg-slate-100 text-slate-600">💬 ${it.comments}</button>
            ${isPost && it.is_mine ? `<button onclick="deletePost('${it.id}')" class="${btn} bg-slate-100 text-slate-500" title="Ištrinti">🗑</button>` : ""}
          </div>
        </div>
        ${isPost ? `<p class="text-sm whitespace-pre-line">${esc(it.text)}</p>
          ${it.workout ? `<div class="bg-slate-50 rounded-xl p-3 border border-slate-100"><div class="text-xs font-semibold text-indigo-600 mb-1">🏋️ ${esc(it.workout.title)} · ${Number(it.workout.duration_min).toString()} min</div>${wkBlock(it.workout)}</div>` : ""}`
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
  popularUsersActive = false;
  await loadUserResults();
}
async function showPopularUsers() {
  popularUsersActive = true;
  await loadUserResults();
}
async function loadUserResults() {
  await act(async () => {
    const query = userQ.value.trim();
    const path = popularUsersActive
      ? "/users/popular"
      : query ? `/search/users?q=${encodeURIComponent(query)}` : "/search/users";
    const rows = await apiJson(path);
    userResults.innerHTML = rows.map(u => `
      <li class="flex justify-between items-center bg-slate-50 p-2 rounded-xl"><span class="flex items-center gap-2 min-w-0">${avatar(u.name)}<span class="truncate">${esc(u.name)}${Number.isInteger(u.followers) ? `<small class="block text-slate-500">${u.followers} sekėjų</small>` : ""}</span></span>
        ${myFollowing.includes(u.id)
          ? `<button onclick="unfollowUser('${u.id}')" class="${btn} bg-slate-200">Nebesekti</button>`
          : `<button onclick="followUser('${u.id}')" class="${btn} bg-indigo-600 text-white">Sekti</button>`}</li>`).join("") || "<li class='text-slate-400'>Nieko nerasta</li>";
  });
}
const followUser = id => act(async () => { await apiJson(`/users/${id}/follow`, { method: "POST" }); await loadCommunity(); await loadUserResults(); }, "Dabar seki šį sportininką");
const unfollowUser = id => act(async () => { await apiJson(`/users/${id}/follow`, { method: "DELETE" }); await loadCommunity(); await loadUserResults(); });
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
    const isAdmin = localStorage.getItem("role") === "admin";
    const ownsGym = gyms.some(g => g.is_owner);
    gymManagementControls.classList.toggle("hidden", !isAdmin && !ownsGym);
    createGymControls.classList.toggle("hidden", !isAdmin);
    gymControlsDivider.classList.toggle("hidden", !isAdmin);
    classCreateControls.classList.toggle("hidden", !isAdmin && !ownsGym);
    gymList.innerHTML = gyms.map(g => {
      const canManagePrices = isAdmin || g.is_owner;
      const priceFor = name => {
        const membership = (g.membership_types || []).find(m => String(m.name || "").trim().toLowerCase() === name.toLowerCase());
        const price = Number(membership?.price_eur);
        return Number.isFinite(price) ? price.toFixed(2) : "";
      };
      return `
        <div class="${card} space-y-3">
          <div class="flex justify-between items-center gap-3">
            <div class="min-w-0"><div class="font-bold">🏢 ${esc(g.name)} ${g.is_mine ? '<span class="text-xs bg-emerald-100 text-emerald-700 px-2 py-0.5 rounded-full">mano klubas</span>' : ""}</div>
              <div class="text-xs text-slate-500">${esc(g.city)}, ${esc(g.address)} · ${esc(g.opening_hours)} · ${g.members} nariai · Savininkas: ${esc(g.owner_name || "Nežinomas")}</div>
              <div class="text-xs text-slate-500">Įranga: ${esc((g.equipment || []).join(", ") || "-")} · ${(g.membership_types || []).map(m => `${esc(m.name)} ${m.price_eur}€`).join(", ")}</div></div>
            <div class="flex flex-col gap-2 items-end shrink-0">
              ${g.is_mine ? "" : `<button onclick="joinGym('${g.id}')" class="${btn} bg-indigo-600 text-white">Rinktis</button>`}
              <button onclick="toggleGymFollow('${g.id}', ${g.is_followed})" class="${btn} bg-slate-100 text-slate-600">${g.is_followed ? "Nebesekti" : "Sekti"}</button>
            </div>
          </div>
          ${canManagePrices ? `<div class="grid sm:grid-cols-2 lg:grid-cols-[1fr_1fr_auto] gap-2 items-end border-t pt-3">
            <label class="text-xs text-slate-600">Mėnesio kaina (€)
              <input id="gym-monthly-${g.id}" type="number" min="0" max="10000" step="0.01" value="${priceFor("Mėnesio")}" class="mt-1 w-full border border-slate-200 p-2 rounded-lg text-sm" />
            </label>
            <label class="text-xs text-slate-600">Metinė kaina (€)
              <input id="gym-annual-${g.id}" type="number" min="0" max="10000" step="0.01" value="${priceFor("Metinė")}" class="mt-1 w-full border border-slate-200 p-2 rounded-lg text-sm" />
            </label>
            <button onclick="updateGymPrices('${g.id}')" class="${btn} bg-indigo-600 text-white">Išsaugoti kainas</button>
          </div>` : ""}
        </div>`;
    }).join("") || empty("🏢", isAdmin ? "Klubų dar nėra. Sukurk pirmą!" : "Neseki nė vieno klubo. Rask klubą paieškoje ir pradėk jį sekti.");
    cGym.innerHTML = gyms.filter(g => g.is_owner).map(g => `<option value="${g.id}">${esc(g.name)}</option>`).join("") || "<option value=''>(neturi klubo)</option>";
    if (isAdmin) cGym.innerHTML = gyms.map(g => `<option value="${g.id}">${esc(g.name)}</option>`).join("") || "<option value=''>Pirma sukurk klubą</option>";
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
const toggleGymFollow = (id, isFollowing) => act(async () => {
  await apiJson(`/gyms/${id}/follow`, { method: isFollowing ? "DELETE" : "POST" });
  await loadGyms();
  if (sType.value === "gyms") await runSearch();
}, isFollowing ? "Klubo nebeseki" : "Pradėjai sekti klubą");
const signupClass = id => act(async () => {
  await apiJson(`/classes/${id}/signup`, { method: "POST" });
  loadGyms();
  if (sType.value === "classes") runSearch();
}, "Užsiregistravai!");
const cancelClass = id => act(async () => {
  await apiJson(`/classes/${id}/signup`, { method: "DELETE" });
  loadGyms();
  if (sType.value === "classes") runSearch();
}, "Registracija atšaukta");
const selectClassGym = (gymId, isFollowed) => act(async () => {
  if (!isFollowed) await apiJson(`/gyms/${gymId}/follow`, { method: "POST" });
  await apiJson(`/gyms/${gymId}/join`, { method: "POST" });
  loadGyms();
  runSearch();
}, "Pasirinkai šį klubą");
function setClassMinDate() {
  const localNow = new Date(Date.now() - new Date().getTimezoneOffset() * 60000);
  cStart.min = localNow.toISOString().slice(0, 16);
}
const createGym = () => act(async () => {
  const name = gName.value.trim();
  const city = gCity.value.trim();
  const address = gAddr.value.trim();
  const equipment = gEquip.value.split(",").map(x => x.trim()).filter(Boolean);
  if (!name || !city || !address) throw new Error("Įveskite klubo pavadinimą, miestą ir adresą");
  if (name.length > 100 || city.length > 60 || address.length > 200) throw new Error("Patikrinkite klubo laukų ilgį");
  if (equipment.length > 30 || equipment.some(item => item.length > 50)) throw new Error("Galima nurodyti iki 30 įrangos pavadinimų, kiekvienas iki 50 simbolių");
  await apiJson("/gyms", { method: "POST", body: JSON.stringify({
    name, city, address, equipment,
    membership_types: [{ name: "Mėnesio", price_eur: 35 }, { name: "Metinė", price_eur: 330 }] }) });
  gName.value = gCity.value = gAddr.value = gEquip.value = ""; loadGyms();
}, "Klubas sukurtas");
const updateGymPrices = id => act(async () => {
  const parsePrice = (inputId, label) => {
    const raw = document.getElementById(inputId).value.trim().replace(",", ".");
    if (!/^\d+(\.\d{1,2})?$/.test(raw)) throw new Error(`${label} turi būti nuo 0 iki 10000 € (iki 2 skaitmenų po kablelio)`);
    const value = Number(raw);
    if (!Number.isFinite(value) || value < 0 || value > 10000) {
      throw new Error(`${label} turi būti nuo 0 iki 10000 €`);
    }
    return value;
  };
  await apiJson(`/gyms/${id}/membership-prices`, {
    method: "PATCH",
    body: JSON.stringify({
      monthly_price_eur: parsePrice(`gym-monthly-${id}`, "Mėnesio kaina"),
      annual_price_eur: parsePrice(`gym-annual-${id}`, "Metinė kaina"),
    }),
  });
  loadGyms();
}, "Narystės kainos atnaujintos");
const createClass = () => act(async () => {
  if (!cGym.value) throw new Error("Pirmiausia sukurk klubą");
  const title = cTitle.value.trim();
  const startsAt = new Date(cStart.value);
  const capacity = Number(cCap.value);
  if (!title || title.length > 100) throw new Error("Įveskite treniruotės pavadinimą (iki 100 simbolių)");
  if (!cStart.value || Number.isNaN(startsAt.getTime()) || startsAt.getTime() <= Date.now()) {
    throw new Error("Treniruotės pradžios laikas turi būti ateityje");
  }
  if (!Number.isInteger(capacity) || capacity < 1 || capacity > 200) {
    throw new Error("Vietų skaičius turi būti sveikasis skaičius nuo 1 iki 200");
  }
  await apiJson(`/gyms/${cGym.value}/classes`, { method: "POST", body: JSON.stringify({
    title, starts_at: startsAt.toISOString(), capacity }) });
  cTitle.value = cStart.value = cCap.value = ""; loadGyms();
}, "Grupinė treniruotė paskelbta");

// ---------- PAIEŠKA (Elasticsearch) ----------
const SEARCH_FILTERS = {
  exercises: [["category", "Kategorija (pvz. Jėga)"], ["muscle_group", "Raumenų grupė (pvz. Krūtinė)"]],
  gyms: [["city", "Miestas"], ["equipment", "Įranga"]],
  classes: [["city", "Miestas"], ["gym_name", "Klubas"]],
  users: [],
};
function onSearchType() {
  const f = SEARCH_FILTERS[sType.value];
  [sF1, sF2].forEach((el, i) => { el.classList.toggle("hidden", !f[i]); el.placeholder = f[i] ? f[i][1] : ""; el.value = ""; });
  searchResults.innerHTML = "";
  runSearch();
}
async function runSearch() {
  const type = sType.value, p = new URLSearchParams();
  if (sQ.value.trim()) p.set("q", sQ.value.trim());
  SEARCH_FILTERS[type].forEach(([key], i) => { const v = [sF1, sF2][i].value.trim(); if (v) p.set(key, v); });
  await act(async () => {
    const rows = await apiJson(`/search/${type}?${p}`);
    searchResults.innerHTML = rows.map(r => {
      if (type === "classes") {
        const action = r.signed_up
          ? `<button onclick="cancelClass('${r.id}')" class="${btn} bg-slate-200">Atšaukti registraciją</button>`
          : !r.is_followed
            ? `<button onclick="selectClassGym('${r.gym_id}', false)" class="${btn} bg-indigo-600 text-white">Pasirinkti klubą</button>`
            : r.free_spots === 0
              ? `<button disabled class="${btn} bg-slate-100 text-slate-400">Vietų nėra</button>`
              : `<button onclick="signupClass('${r.id}')" class="${btn} bg-indigo-600 text-white">Registruotis</button>`;
        return `<div class="${card} flex items-center justify-between gap-3">
          <div class="min-w-0"><div class="font-bold">${esc(r.title)} · ${esc(r.gym_name)}</div>
            <div class="text-xs text-slate-500">${esc(r.city)} · ${esc(r.address)} · ${fmtDate(r.starts_at)}</div>
            <div class="text-xs text-slate-500">${esc(r.trainer || "Treneris nenurodytas")} · Laisvos vietos: ${r.free_spots}/${r.capacity}</div></div>
          ${action}
        </div>`;
      }
      return `<div class="${card}"><div class="font-bold">${esc(r.name)}</div>
        <div class="text-xs text-slate-500">${esc(r.description || r.address || "")} ${r.city ? "· " + esc(r.city) : ""}</div>
        <div class="text-xs mt-1 text-indigo-600">${esc(r.category || "")} ${esc(r.muscle_group || "")} ${esc((r.equipment || []).join(", "))}</div>
      ${type === "users" ? `<button onclick="followUser('${r.id}')" class="${btn} bg-indigo-600 text-white mt-2">Sekti</button>` : ""}
      ${type === "gyms" ? `<button onclick="toggleGymFollow('${r.id}', ${r.is_followed})" class="${btn} ${r.is_followed ? "bg-slate-100 text-slate-600" : "bg-indigo-600 text-white"} mt-2">${r.is_followed ? "Nebesekti" : "Sekti klubą"}</button>` : ""}</div>`;
    }).join("")
      || empty("🔎", "Nieko nerasta. Pabandyk kitą frazę.");
  });
}

// ---------- STATISTIKA ----------
const bars = (rows, label, value, unit) => {
  const max = Math.max(1, ...rows.map(r => r[value]));
  return rows.map(r => `<div class="flex items-center gap-2 text-xs my-1"><span class="w-28 truncate">${esc(r[label])}</span>
    <div class="flex-1 bg-slate-100 rounded h-3"><div class="bar-fill h-3 rounded" style="width:${r[value] / max * 100}%"></div></div>
    <span class="w-16 text-right">${Math.round(r[value])} ${unit}</span></div>`).join("") || "<p class='text-xs text-slate-400'>Nėra duomenų</p>";
};
let statsData = null;
function renderStatsPanels() {
  if (!statsData) return;
  const { w, m, g, c, a, t } = statsData;
  const panel = (title, body) => `<div class="${card}"><h3 class="font-bold mb-2">${title}</h3>${body}</div>`;
  const weeklyData = [...w.data].sort((a, b) => b.week.localeCompare(a.week));
  const panels = [
    ["weekly-volume", panel("Pakeltas svoris per savaitę", bars(weeklyData, "week", "volume_kg", "kg"))],
    ["weekly-workouts", panel("Treniruotės per savaitę", bars(weeklyData, "week", "workouts", "tren."))],
    ["muscles", panel("Dažniausiai treniruojamos raumenų grupės", bars(m.data, "muscle_group", "sets", "serijų"))],
    ["gyms", panel("Populiariausi klubai", bars(g.data, "gym", "members", "narių"))],
    ["classes", panel("Populiariausios grupinės", bars(c.data, "class", "signups", "reg."))],
    ["active-users", panel("Aktyviausi sekami vartotojai (30 d.)", bars(a.data, "user", "workouts", "tren."))],
    ["top-workouts", panel("Daugiausia patiktukų tarp sekamų", bars(t.data.map(x => ({ ...x, name: `${x.title} (${x.author})` })), "name", "likes", "♥"))],
  ];
  const visible = new Set([...document.querySelectorAll(".stats-toggle:checked")].map(input => input.value));
  statsPanels.innerHTML = panels.filter(([id]) => visible.has(id)).map(([, html]) => html).join("")
    || empty("📊", "Pasirinkite bent vieną statistikos bloką.");
}
async function loadStats() {
  await act(async () => {
    const [w, m, g, c, a, t] = await Promise.all(["weekly", "muscles", "popular-gyms", "popular-classes", "active-users", "top-workouts"].map(p => apiJson(`/stats/${p}`)));
    statsData = { w, m, g, c, a, t };
    renderStatsPanels();
  });
}
