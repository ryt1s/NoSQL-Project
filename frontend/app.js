const API = "http://localhost:8000";
let token = localStorage.getItem("token");
let chartInstance = null;
let selectedEx = null, draftExList = [];
let selectedFood = null;
let statsState = { workouts: 0, todayKcal: 0, weight: null };

const headers = () => ({ "Content-Type": "application/json", "Authorization": `Bearer ${token}` });

function notify(msg, ok = true) {
  const t = document.getElementById("toast");
  t.textContent = msg;
  t.className = `fixed bottom-5 right-5 px-4 py-3 rounded-xl shadow-lg text-sm font-medium text-white z-50 ${ok ? "bg-emerald-600" : "bg-red-600"}`;
  setTimeout(() => t.classList.add("hidden"), 3000);
}

function switchAuth(mode) {
  loginForm.classList.toggle("hidden", mode !== "login");
  regForm.classList.toggle("hidden", mode !== "register");
  tabLoginBtn.className = mode === "login" ? "flex-1 py-2 text-sm font-semibold rounded-lg bg-white shadow text-indigo-600" : "flex-1 py-2 text-sm font-semibold rounded-lg text-slate-500";
  tabRegBtn.className = mode === "register" ? "flex-1 py-2 text-sm font-semibold rounded-lg bg-white shadow text-indigo-600" : "flex-1 py-2 text-sm font-semibold rounded-lg text-slate-500";
}

function showTab(name) {
  document.querySelectorAll(".tab-section").forEach(s => s.classList.add("hidden"));
  document.getElementById(`tab-${name}`).classList.remove("hidden");
  document.querySelectorAll(".nav-btn").forEach(b => {
    const active = b.dataset.tab === name;
    b.className = `nav-btn px-3 py-2 rounded-lg text-sm font-medium ${active ? "bg-indigo-50 text-indigo-700" : "text-slate-600 hover:bg-slate-100"}`;
  });
}

async function login() {
  const res = await fetch(`${API}/auth/login`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email: lEmail.value, password: lPass.value })
  });
  const data = await res.json();
  if (!res.ok) return notify(data.detail || "Klaida jungiantis", false);
  token = data.token;
  localStorage.setItem("token", token);
  localStorage.setItem("name", data.name);
  initApp();
}

async function register() {
  const firstName = rFirstName.value.normalize("NFC").trim().replace(/\s+/g, " ");
  const lastName = rLastName.value.normalize("NFC").trim().replace(/\s+/g, " ");
  const email = rEmail.value.trim();
  const password = rPass.value;
  const namePartPattern = /^[\p{L}]+(?:[ '\u2019-][\p{L}]+)*$/u;
  if (!namePartPattern.test(firstName) || !namePartPattern.test(lastName)) {
    return notify("Įveskite vardą ir pavardę (raidės, tarpai, brūkšniai ar apostrofai)", false);
  }
  const name = `${firstName} ${lastName}`;
  if (firstName.length > 40 || lastName.length > 40 || name.length > 80) {
    return notify("Vardas ir pavardė kartu negali viršyti 80 simbolių", false);
  }
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email) || email.length > 254) {
    return notify("Įveskite galiojantį el. pašto adresą", false);
  }
  if (password.length < 6 || new TextEncoder().encode(password).length > 72) {
    return notify("Slaptažodis turi būti bent 6 simbolių ir neviršyti 72 UTF-8 baitų", false);
  }
  const res = await fetch(`${API}/auth/register`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ first_name: firstName, last_name: lastName, email, password })
  });
  const data = await res.json();
  if (!res.ok) return notify(data.detail?.[0]?.msg || data.detail || "Registracijos klaida", false);
  token = data.token;
  localStorage.setItem("token", token);
  localStorage.setItem("name", name);
  notify("Paskyra sukurta!");
  initApp();
}

async function logout() {
  await fetch(`${API}/auth/logout`, { method: "POST", headers: headers() });
  localStorage.clear();
  location.reload();
}

async function initApp() {
  if (!token) {
    authScreen.classList.remove("hidden");
    appScreen.classList.add("hidden");
    return;
  }

  try {
    const res = await fetch(`${API}/auth/me`, {
      headers: headers()
    });

    if (!res.ok) {
      localStorage.removeItem("token");
      localStorage.removeItem("name");
      localStorage.removeItem("role");
      token = null;

      authScreen.classList.remove("hidden");
      appScreen.classList.add("hidden");
      return;
    }

    const currentUser = await res.json();
    localStorage.setItem("role", currentUser.role || "user");
    authScreen.classList.add("hidden");
    appScreen.classList.remove("hidden");
    userName.textContent = localStorage.getItem("name") || "";

    await loadMeals();
    await loadAnalytics();
    loadWorkouts();
    loadWeights();

  } catch (error) {
    notify("Nepavyko prisijungti prie serverio", false);
  }
}

async function loadAnalytics() {
  const res = await fetch(`${API}/analytics/summary`, { headers: headers() });
  if (res.status === 401) return logout();
  const { data } = await res.json();
  statsState.workouts = data.workouts_count || 0;
  statsState.weight = data.latest_weight_kg;

  statsGrid.innerHTML = [
    ["Treniruotės", data.workouts_count, "text-indigo-600"],
    ["Treniruočių min.", data.total_workout_minutes, "text-violet-600"],
    ["Pakeltas svoris", `${data.total_volume_kg} kg`, "text-emerald-600"],
    ["Šiandienos kalorijos", `${statsState.todayKcal} kcal`, "text-amber-600"]
  ].map(([k, v, c]) => `<div class="bg-white p-5 rounded-2xl shadow-sm border border-slate-100"><div class="text-xs text-slate-500 font-medium">${k}</div><div class="text-2xl font-extrabold mt-1 ${c}">${v}</div></div>`).join("");
  loadGoals();
}

// --- TRENIRUOTĖS ---
async function searchExercises() {
  const q = exSearch.value.trim();
  const category = exCategory.value;
  const muscleGroup = exMuscleGroup.value;

  const params = new URLSearchParams();

  if (q) params.append("q", q);
  if (category) params.append("category", category);
  if (muscleGroup) params.append("muscle_group", muscleGroup);

  const url = q
    ? `${API}/search/exercises?${params}`
    : `${API}/exercises?${params}`;

  const res = await fetch(url);

  if (!res.ok) {
    exSearchResults.innerHTML = `<li class="text-slate-400 p-1">Klaida</li>`;
    return;
  }

  const items = await res.json();

  exSearchResults.innerHTML = items.length ? items.map(i =>
    `<li onclick='pickEx(${JSON.stringify(i)})' class="p-2 bg-slate-50 hover:bg-indigo-50 rounded-lg cursor-pointer flex justify-between">
      <b>${i.name}</b>
      <span class="text-slate-400">${i.muscle_group}</span>
    </li>`
  ).join("") : `<li class="text-slate-400 p-1">Nerasta</li>`;
}

function pickEx(ex) {
  selectedEx = ex;
  selectedExName.textContent = ex.name;
  exSearchResults.innerHTML = ""; // uždaro sąrašą
  setsContainer.innerHTML = "";
  addSetRow();
  selectedExBox.classList.remove("hidden");
}

function addSetRow() {
  if (setsContainer.children.length >= 10) return notify("Vienam pratimui galima įvesti iki 10 serijų", false);
  const idx = setsContainer.children.length + 1;
  const row = document.createElement("div");
  row.className = "set-row bg-white p-2 rounded-lg border space-y-1.5";
  row.innerHTML = `
    <div class="flex justify-between items-center font-medium text-slate-600">
      <span>Serija ${idx}</span>
      ${idx > 1 ? `<button onclick="this.closest('.set-row').remove()" class="text-red-500 text-[11px]">✕</button>` : ""}
    </div>
    <div class="grid grid-cols-2 gap-2">
      <div>
        <label class="block text-[11px] text-slate-500 mb-0.5">Pakartojimai</label>
        <input type="number" min="0.1" max="50" step="0.1" class="s-reps w-full border p-1.5 rounded" placeholder="0.1–50" />
      </div>
      <div>
        <label class="block text-[11px] text-slate-500 mb-0.5">Svoris (kg)</label>
        <input type="number" min="0" max="500" step="0.01" class="s-weight w-full border p-1.5 rounded" placeholder="0–500 kg" />
      </div>
    </div>`;
  setsContainer.appendChild(row);
}

function addExToWorkout() {
  if (!selectedEx) return;
  const sets = [...setsContainer.querySelectorAll(".set-row")].map(r => ({
    reps: +r.querySelector(".s-reps").value,
    weight_kg: +r.querySelector(".s-weight").value || 0
  })).filter(s => s.reps > 0);

  if (!sets.length) return notify("Įveskite bent vienos serijos pakartojimus", false);
  if (sets.some(s => s.reps > 50 || Math.abs(s.reps * 10 - Math.round(s.reps * 10)) > 1e-8 ||
      s.weight_kg < 0 || s.weight_kg > 500 || Math.abs(s.weight_kg * 100 - Math.round(s.weight_kg * 100)) > 1e-8)) {
    return notify("Pakartojimai: 0.1–50 (1 skaitmuo po kablelio); svoris: 0–500 kg (2 skaitmenys po kablelio)", false);
  }
  draftExList.push({ exercise_id: selectedEx.id, exercise_name: selectedEx.name, sets });

  draftExercises.innerHTML = draftExList.map(e =>
    `<li class="p-2 bg-slate-100 rounded-lg">✓ <b>${e.exercise_name}</b> (${e.sets.map(s => `${s.reps}×${s.weight_kg}kg`).join(", ")})</li>`
  ).join("");

  selectedExBox.classList.add("hidden");
  exSearch.value = ""; exSearchResults.innerHTML = "";
}

async function saveWorkout() {
  const rawDuration = wMin.value.trim().replace(",", ".");
  const duration = Number(rawDuration);
  if (!/^\d{1,3}(\.\d{1,2})?$/.test(rawDuration) || !Number.isFinite(duration) || duration <= 0 || duration > 300) {
    return notify("Trukmė turi būti nuo 0.01 iki 300 min. (iki 2 skaitmenų po kablelio)", false);
  }
  const res = await fetch(`${API}/workouts`, {
    method: "POST", headers: headers(),
    body: JSON.stringify({ title: wTitle.value, duration_min: duration, exercises: draftExList })
  });
  if (!res.ok) return notify("Patikrinkite laukus", false);
  wTitle.value = ""; draftExList = []; draftExercises.innerHTML = "";
  notify("Treniruotė išsaugota!");
  loadWorkouts(); loadAnalytics();
}

async function loadWorkouts() {
  const res = await fetch(`${API}/workouts`, { headers: headers() });
  const items = await res.json();
  workoutList.innerHTML = items.map(w => `
    <li class="p-4 bg-slate-50 rounded-xl flex justify-between items-start gap-4">
      <div class="space-y-1.5">
        <div class="font-semibold">${w.title} <span class="text-xs font-normal text-slate-500">· ${Number(w.duration_min).toString()} min · ${w.date.slice(0,10)}</span></div>
        <div class="space-y-1 text-xs text-slate-600">
          ${w.exercises.map(e => `<div>• <b>${e.exercise_name}</b>: ${e.sets.map((s, i) => `S${i+1}: ${s.reps} pak. (${s.weight_kg} kg)`).join(" · ")}</div>`).join("") || "<div>Be pratimų</div>"}
        </div>
      </div>
      <button onclick="delWorkout('${w.id}')" class="text-xs text-red-500 hover:underline">Trinti</button>
    </li>`).join("") || `<li class="text-sm text-slate-400">Treniruočių dar nėra</li>`;
}

async function delWorkout(id) {
  await fetch(`${API}/workouts/${id}`, { method: "DELETE", headers: headers() });
  loadWorkouts(); loadAnalytics();
}

// --- MITYBA ---
async function searchFood() {
  const q = foodSearch.value.trim();
  const url = q ? `${API}/search/food?q=${encodeURIComponent(q)}` : `${API}/food-items`;
  const res = await fetch(url);
  if (!res.ok) { foodSearchResults.innerHTML = `<li class="text-slate-400 p-1">Klaida</li>`; return; }
  const items = await res.json();
  foodSearchResults.innerHTML = items.length ? items.map(f =>
    `<li onclick='pickFood(${JSON.stringify(f)})' class="p-2 bg-slate-50 hover:bg-emerald-50 rounded-lg cursor-pointer flex justify-between"><b>${f.name}</b><span class="text-slate-500">${f.calories_per_100g} kcal/100g</span></li>`
  ).join("") : `<li class="text-slate-400 p-1">Nerasta</li>`;
}

function toggleNewFood() {
  newFoodBox.classList.toggle("hidden");
  selectedFoodBox.classList.add("hidden");
  foodSearchResults.innerHTML = "";
}

async function createNewFood() {
  const payload = {
    name: nfName.value.trim(),
    calories_per_100g: +nfKcal.value,
    protein_per_100g: +nfProt.value || 0,
    carbs_per_100g: +nfCarb.value || 0,
    fat_per_100g: +nfFat.value || 0
  };
  if (!payload.name || payload.calories_per_100g <= 0) return notify("Įveskite pavadinimą ir kalorijas", false);

  const res = await fetch(`${API}/food-items`, { method: "POST", headers: headers(), body: JSON.stringify(payload) });
  const data = await res.json();
  if (!res.ok) return notify(data.detail?.[0]?.msg || data.detail || "Nepavyko sukurti produkto", false);

  nfName.value = ""; nfKcal.value = ""; nfProt.value = ""; nfCarb.value = ""; nfFat.value = "";
  newFoodBox.classList.add("hidden");
  notify("Produktas pridėtas!");
  pickFood(data);
}

function pickFood(f) {
  selectedFood = f;
  selectedFoodName.textContent = f.name;
  selectedFoodMacros.textContent = `${f.calories_per_100g} kcal / 100 g · B: ${f.protein_per_100g ?? 0} g · A: ${f.carbs_per_100g ?? 0} g · R: ${f.fat_per_100g ?? 0} g`;
  foodSearchResults.innerHTML = "";
  newFoodBox.classList.add("hidden");
  selectedFoodBox.classList.remove("hidden");
  calcKcal();
}

function calcKcal() {
  if (!selectedFood) return;
  const ratio = (+mealGrams.value || 0) / 100;
  calcCalories.textContent = Math.round((selectedFood.calories_per_100g || 0) * ratio);
  const p = ((selectedFood.protein_per_100g || 0) * ratio).toFixed(1);
  const c = ((selectedFood.carbs_per_100g || 0) * ratio).toFixed(1);
  const f = ((selectedFood.fat_per_100g || 0) * ratio).toFixed(1);
  calcMacros.textContent = `Baltymai: ${p} g · Angliavandeniai: ${c} g · Riebalai: ${f} g`;
}

async function saveMeal() {
  if (!selectedFood) return;
  const res = await fetch(`${API}/meals`, {
    method: "POST", headers: headers(),
    body: JSON.stringify({
      food_id: selectedFood.id, food_name: selectedFood.name,
      grams: +mealGrams.value, calories: +calcCalories.textContent, meal_type: mealType.value
    })
  });
  if (!res.ok) return notify("Klaida įrašant maistą", false);
  selectedFoodBox.classList.add("hidden");
  notify("Maistas pridėtas!");
  await loadMeals(); loadAnalytics();
}

async function loadMeals() {
  const res = await fetch(`${API}/meals`, { headers: headers() });
  const items = await res.json();
  const today = new Date();

statsState.todayKcal = items
  .filter(m => {
    const mealDate = new Date(m.date);

    return (
      mealDate.getFullYear() === today.getFullYear() &&
      mealDate.getMonth() === today.getMonth() &&
      mealDate.getDate() === today.getDate()
    );
  })
  .reduce((sum, m) => sum + Number(m.calories || 0), 0);

  const order = ["Pusryčiai", "Pietūs", "Vakarienė", "Užkandis"];
  const grouped = {};
  items.forEach(m => (grouped[m.meal_type] ||= []).push(m));

  const keys = [...order.filter(k => grouped[k]), ...Object.keys(grouped).filter(k => !order.includes(k))];

  mealList.innerHTML = keys.length ? keys.map(type => `
    <li class="p-4 bg-slate-50 rounded-xl space-y-2">
      <div class="font-bold text-sm text-slate-700">${type}</div>
      <ol class="space-y-1.5 text-sm">
        ${grouped[type].map((m, i) => `
          <li class="flex justify-between items-center bg-white px-3 py-2 rounded-lg border border-slate-100">
            <span><b class="text-slate-400 mr-1">${i + 1}.</b> <b>${m.food_name}</b> <span class="text-xs text-slate-500">(${m.grams} g)</span></span>
            <div class="flex items-center gap-3">
              <b class="text-amber-600 text-xs">${m.calories} kcal</b>
              <button onclick="delMeal('${m.id}')" class="text-xs text-red-500 hover:underline">Trinti</button>
            </div>
          </li>`).join("")}
      </ol>
    </li>`).join("") : `<li class="text-sm text-slate-400">Įrašų dar nėra</li>`;
}

async function delMeal(id) {
  await fetch(`${API}/meals/${id}`, { method: "DELETE", headers: headers() });
  await loadMeals(); loadAnalytics();
}

// --- SVORIS IR TIKSLAI ---
async function loadWeights() {
  const res = await fetch(`${API}/weights`, { headers: headers() });
  const items = await res.json();
  weightList.innerHTML = items.slice().reverse().map(w => `<li class="flex justify-between p-2.5 bg-slate-50 rounded-xl"><span>${w.date.slice(0,10)}</span><b>${w.weight_kg} kg</b></li>`).join("");
  renderChart(items);
}

function renderChart(items) {
  const ctx = document.getElementById("weightChart");
  if (chartInstance) chartInstance.destroy();
  chartInstance = new Chart(ctx, {
    type: "line",
    data: {
      labels: items.map(w => w.date.slice(0, 10)),
      datasets: [{ label: "Svoris (kg)", data: items.map(w => w.weight_kg), borderColor: "#4f46e5", backgroundColor: "rgba(79,70,229,0.1)", fill: true, tension: 0.3 }]
    },
    options: { plugins: { legend: { display: false } } }
  });
}

async function addWeight() {
  const weight = Number(newWeight.value);
  if (!Number.isFinite(weight) || weight < 20 || weight > 300) {
    return notify("Svoris turi būti 20–300 kg", false);
  }
  const res = await fetch(`${API}/weights`, { method: "POST", headers: headers(), body: JSON.stringify({ weight_kg: weight }) });
  if (!res.ok) return notify("Svoris turi būti 20–300 kg", false);
  newWeight.value = "";
  notify("Svoris užregistruotas!");
  loadWeights(); loadAnalytics();
}

function onGoalTypeChange() {
  const type = goalType.value;
  const isWeight = type === "weight";
  goalDeadlineWrap.classList.toggle("hidden", !isWeight);
  goalVal.min = isWeight ? "20" : "0.01";
  goalVal.step = isWeight ? "0.1" : "any";
  if (isWeight) goalVal.max = "300";
  else goalVal.removeAttribute("max");
  const placeholders = { weight: "pvz. 80", workouts_per_week: "pvz. 4", daily_calories: "pvz. 2200" };
  goalVal.placeholder = placeholders[type] || "Reikšmė";
}

async function addGoal() {
  const val = +goalVal.value;
  if (!val || val <= 0) return notify("Įveskite teigiamą reikšmę", false);
  if (goalType.value === "weight" && (val < 20 || val > 300)) {
    return notify("Tikslinis svoris turi būti 20–300 kg", false);
  }

  const payload = { goal_type: goalType.value, target_value: val };
  if (goalType.value === "weight" && goalDeadline.value) {
    payload.deadline = `${goalDeadline.value}T23:59:59Z`;
  }

  const res = await fetch(`${API}/goals`, { method: "POST", headers: headers(), body: JSON.stringify(payload) });
  const data = await res.json();
  if (!res.ok) return notify(data.detail?.[0]?.msg || data.detail || "Netinkama reikšmė", false);

  goalVal.value = ""; goalDeadline.value = "";
  notify("Tikslas išsaugotas!");
  loadGoals();
}

async function loadGoals() {
  const res = await fetch(`${API}/goals`, { headers: headers() });
  const items = await res.json();
  const labels = { weight: "Tikslinis svoris", workouts_per_week: "Treniruotės per savaitę", daily_calories: "Dienos kalorijos" };

  const html = items.map(g => {
    let badge = "", mainText = "", subText = "", pct = 0;

    if (g.goal_type === "daily_calories") {
      badge = "Kasdien";
      pct = Math.min(100, Math.round((statsState.todayKcal / g.target_value) * 100));
      mainText = `${statsState.todayKcal} / ${g.target_value} kcal`;
      subText = `${pct}% dienos normos`;
    } else if (g.goal_type === "workouts_per_week") {
      badge = "Kas savaitę";
      pct = Math.min(100, Math.round((statsState.workouts / g.target_value) * 100));
      mainText = `${statsState.workouts} / ${g.target_value} treniruotės`;
      subText = `${pct}% savaitės tikslo`;
    } else if (g.goal_type === "weight") {
      badge = g.deadline ? `Iki ${g.deadline.slice(0, 10)}` : "Be termino";
      const cur = statsState.weight ?? "-";
      const diff = statsState.weight ? Math.abs(statsState.weight - g.target_value).toFixed(1) : null;
      pct = diff !== null ? Math.max(10, Math.min(100, Math.round(100 - diff * 5))) : 0;
      mainText = `${cur} → ${g.target_value} kg`;
      subText = diff !== null ? `Liko ${diff} kg` : "Įveskite dabartinį svorį";
    }

    return `
      <li class="p-4 bg-slate-50 border border-slate-100 rounded-xl space-y-2">
        <div class="flex justify-between items-center">
          <span class="font-semibold text-sm text-slate-800">${labels[g.goal_type] || g.goal_type}</span>
          <span class="text-[11px] px-2 py-0.5 rounded-full bg-white border border-slate-200 text-slate-500">${badge}</span>
        </div>
        <div class="flex justify-between items-baseline">
          <span class="text-base font-bold text-indigo-600">${mainText}</span>
          <span class="text-xs text-slate-500">${subText}</span>
        </div>
        <div class="w-full bg-slate-200 h-2 rounded-full overflow-hidden">
          <div class="bg-indigo-600 h-2 rounded-full transition-all" style="width:${pct}%"></div>
        </div>
      </li>`;
  }).join("");

  const empty = `<li class="text-sm text-slate-400">Tikslų nėra</li>`;
  goalList.innerHTML = html || empty;
  overviewGoals.innerHTML = html || empty;
}
initApp();