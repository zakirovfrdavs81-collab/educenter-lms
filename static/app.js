const tg = window.Telegram?.WebApp;
if (tg) {
  tg.ready();
  tg.expand();
  if (tg.initData) {
    document.getElementById("env-badge").innerText = "Telegram Mini App (Faol)";
  }
}

let authToken = localStorage.getItem("edu_token") || "";
let currentUser = null;
let selectedGroupId = null;

const ROLE_LABELS = {
  manager: "👑 Menejer",
  admin: "🛡️ Admin",
  teacher: "👨‍🏫 O'qituvchi",
  student: "🎓 O'quvchi",
  parent: "👨‍👩‍👦 Ota-ona",
};

const PDP_TELEGRAM_URL = "https://t.me/pdpjunioruz_bot";

function openTelegramBot() {
  if (tg?.openTelegramLink) {
    tg.openTelegramLink(PDP_TELEGRAM_URL);
  } else {
    window.open(PDP_TELEGRAM_URL, "_blank", "noopener,noreferrer");
  }
}

function showToast(msg, isError = false) {
  const el = document.getElementById("toast");
  el.innerText = msg;
  el.style.background = isError ? "#ef4444" : "#10b981";
  el.style.display = "block";
  setTimeout(() => (el.style.display = "none"), 2800);
}

async function api(path, options = {}) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (authToken) headers["Authorization"] = `Bearer ${authToken}`;
  const res = await fetch(path, { ...options, headers });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || "Xatolik yuz berdi");
  return data;
}

function formatMoney(n) {
  return Number(n || 0).toLocaleString("uz-UZ") + " so'm";
}

async function loadPublicCourses() {
  try {
    const courses = await api("/api/courses");
    const box = document.getElementById("public-courses-list");
    box.innerHTML = courses
      .map(
        (c) => `
      <div class="item-row">
        <div>
          <strong>${c.title}</strong>
          <div class="muted">${c.description || ""} • ${c.duration_months} oy</div>
        </div>
        <span class="badge">${formatMoney(c.monthly_price)}/oy</span>
      </div>`
      )
      .join("");
  } catch (e) {
    console.error(e);
  }
}

async function handleLogin(e) {
  e.preventDefault();
  const phone = document.getElementById("login-phone").value;
  const password = document.getElementById("login-password").value;
  await quickLogin(phone, password);
}

async function quickLogin(phone, password) {
  document.getElementById("login-error").innerText = "";
  try {
    const res = await api("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ phone, password }),
    });
    authToken = res.access_token;
    localStorage.setItem("edu_token", authToken);
    currentUser = res.user;
    openDashboard();
  } catch (err) {
    document.getElementById("login-error").innerText = err.message;
  }
}

function logout() {
  authToken = "";
  currentUser = null;
  localStorage.removeItem("edu_token");
  document.getElementById("dashboard-view").style.display = "none";
  document.getElementById("user-controls").style.display = "none";
  document.getElementById("auth-view").style.display = "block";
}

async function openDashboard() {
  document.getElementById("auth-view").style.display = "none";
  document.getElementById("dashboard-view").style.display = "block";
  document.getElementById("user-controls").style.display = "flex";
  document.getElementById("user-role-badge").innerText = ROLE_LABELS[currentUser.role] || currentUser.role;
  document.getElementById("welcome-name").innerText = `Salom, ${currentUser.full_name}!`;
  document.getElementById("welcome-sub").innerText = `Telefon: ${currentUser.phone}`;

  document.querySelectorAll(".role-panel").forEach((p) => (p.style.display = "none"));
  document.getElementById(`panel-${currentUser.role}`).style.display = "block";
  await refreshDashboard();
}

async function refreshDashboard() {
  if (!currentUser) return;
  if (currentUser.role === "manager") await loadManagerDashboard();
  if (currentUser.role === "admin") await loadAdminDashboard();
  if (currentUser.role === "teacher") await loadTeacherDashboard();
  if (currentUser.role === "student") await loadStudentDashboard();
  if (currentUser.role === "parent") await loadParentDashboard();
}

// ---------------- MANAGER ----------------
async function loadManagerDashboard() {
  const [ov, payments, groups] = await Promise.all([
    api("/api/manager/overview"),
    api("/api/admin/payments"),
    api("/api/admin/groups"),
  ]);

  document.getElementById("manager-stats").innerHTML = `
    <div class="stat-card"><div class="label">Umumiy tushum</div><div class="val" style="font-size:16px;color:#34d399">${formatMoney(ov.paid_total)}</div></div>
    <div class="stat-card"><div class="label">Qarzdorlik</div><div class="val" style="font-size:16px;color:#fbbf24">${formatMoney(ov.pending_total)}</div></div>
    <div class="stat-card"><div class="label">Adminlar</div><div class="val">${ov.users.admin}</div></div>
    <div class="stat-card"><div class="label">O'qituvchilar</div><div class="val">${ov.users.teacher}</div></div>
    <div class="stat-card"><div class="label">O'quvchilar</div><div class="val">${ov.users.student}</div></div>
    <div class="stat-card"><div class="label">Ota-onalar</div><div class="val">${ov.users.parent}</div></div>
  `;

  document.getElementById("manager-tab-courses").innerHTML =
    `<h3>Kurslar bo'yicha statistika va daromad</h3><div class="stack">` +
    ov.courses_breakdown
      .map(
        (c) => `
      <div class="item-row">
        <div>
          <strong>${c.title}</strong>
          <div class="muted">Oylik narx: ${formatMoney(c.monthly_price)} • O'quvchilar: ${c.students} ta</div>
        </div>
        <span class="badge badge-paid">Tushum: ${formatMoney(c.paid_sum)}</span>
      </div>`
      )
      .join("") +
    `</div>`;

  document.getElementById("manager-admins-list").innerHTML =
    `<h3>Mavjud Adminlar</h3><div class="stack">` +
    (ov.admins.length
      ? ov.admins
          .map(
            (a) => `
        <div class="item-row">
          <div><strong>${a.full_name}</strong><div class="muted">${a.phone}</div></div>
          <button class="btn btn-danger btn-sm" onclick="deleteUserByManager(${a.id})">O'chirish</button>
        </div>`
          )
          .join("")
      : `<p class="muted">Adminlar yo'q</p>`) +
    `</div>`;

  document.getElementById("manager-tab-payments").innerHTML =
    `<h3>Barcha to'lovlar</h3><div class="stack">` +
    payments
      .map(
        (p) => `
      <div class="item-row">
        <div><strong>${p.student_name}</strong> <span class="muted">(${p.group_name} • ${p.month_label})</span><div>${formatMoney(p.amount)}</div></div>
        <span class="badge badge-${p.status}">${p.status === "paid" ? "To'langan" : "Kutilmoqda"}</span>
      </div>`
      )
      .join("") +
    `</div>`;

  document.getElementById("manager-tab-groups").innerHTML =
    `<h3>Barcha guruhlar (${groups.length} ta)</h3><div class="stack">` +
    groups
      .map(
        (g) => `
      <div class="item-row">
        <div><strong>${g.name}</strong> — ${g.course_title}<div class="muted">Ustoz: ${g.teacher_name} | ${g.schedule_text}</div></div>
        <span class="badge">${g.students_count} o'quvchi</span>
      </div>`
      )
      .join("") +
    `</div>`;
}

function switchManagerTab(name, btn) {
  document.querySelectorAll("#panel-manager .tab-btn").forEach((b) => b.classList.remove("active"));
  btn.classList.add("active");
  ["courses", "admins", "payments", "groups"].forEach((t) => {
    document.getElementById(`manager-tab-${t}`).style.display = t === name ? (t === "admins" ? "grid" : "block") : "none";
  });
}

async function createAdminByManager(e) {
  e.preventDefault();
  try {
    await api("/api/admin/users", {
      method: "POST",
      body: JSON.stringify({
        full_name: document.getElementById("mgr-admin-name").value,
        phone: document.getElementById("mgr-admin-phone").value,
        password: document.getElementById("mgr-admin-pass").value,
        role: "admin",
      }),
    });
    showToast("Yangi Admin yaratildi!");
    e.target.reset();
    await loadManagerDashboard();
  } catch (err) {
    showToast(err.message, true);
  }
}

async function deleteUserByManager(userId) {
  if (!confirm("Rostdan ham bu adminni o'chirmoqchimisiz?")) return;
  try {
    await api(`/api/manager/users/${userId}`, { method: "DELETE" });
    showToast("Admin o'chirildi!");
    await loadManagerDashboard();
  } catch (err) {
    showToast(err.message, true);
  }
}

// ---------------- ADMIN ----------------
async function loadAdminDashboard() {
  const [ov, payments, groups, users] = await Promise.all([
    api("/api/admin/overview"),
    api("/api/admin/payments"),
    api("/api/admin/groups"),
    api("/api/admin/users"),
  ]);

  document.getElementById("admin-stats").innerHTML = `
    <div class="stat-card"><div class="label">O'quvchilar</div><div class="val">${ov.users.student}</div></div>
    <div class="stat-card"><div class="label">Ota-onalar</div><div class="val">${ov.users.parent}</div></div>
    <div class="stat-card"><div class="label">O'qituvchilar</div><div class="val">${ov.users.teacher}</div></div>
    <div class="stat-card"><div class="label">Guruhlar</div><div class="val">${ov.groups_count}</div></div>
    <div class="stat-card"><div class="label">Tushum</div><div class="val" style="font-size:16px;color:#34d399">${formatMoney(ov.paid_total)}</div></div>
    <div class="stat-card"><div class="label">Kutilmoqda</div><div class="val" style="font-size:16px;color:#fbbf24">${formatMoney(ov.pending_total)}</div></div>
  `;

  document.getElementById("admin-tab-payments").innerHTML =
    `<h3>To'lovlar nazorati</h3><div class="stack">` +
    payments
      .map(
        (p) => `
      <div class="item-row">
        <div>
          <strong>${p.student_name}</strong> <span class="muted">(${p.group_name} • ${p.month_label})</span>
          <div>${formatMoney(p.amount)}</div>
        </div>
        <div class="row-between">
          <span class="badge badge-${p.status}">${p.status === "paid" ? "To'langan" : "Kutilmoqda"}</span>
          ${p.status !== "paid" ? `<button class="btn btn-success btn-sm" onclick="markPaid(${p.id})">Tasdiqlash</button>` : ""}
        </div>
      </div>`
      )
      .join("") +
    `</div>`;

  document.getElementById("admin-tab-groups").innerHTML =
    `<h3>Guruhlar</h3><div class="stack">` +
    groups
      .map(
        (g) => `
      <div class="item-row">
        <div>
          <strong>${g.name}</strong> — ${g.course_title}
          <div class="muted">Ustoz: ${g.teacher_name} | ${g.schedule_text} | ${g.room}</div>
        </div>
        <span class="badge">${g.students_count} o'quvchi</span>
      </div>`
      )
      .join("") +
    `</div>`;

  document.getElementById("admin-tab-users").innerHTML =
    `<h3>Foydalanuvchilar</h3><div class="stack">` +
    users
      .map(
        (u) => `
      <div class="item-row">
        <div><strong>${u.full_name}</strong><div class="muted">${u.phone}</div></div>
        <span class="badge">${ROLE_LABELS[u.role] || u.role}</span>
      </div>`
      )
      .join("") +
    `</div>`;
}

function switchAdminTab(name, btn) {
  document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
  btn.classList.add("active");
  ["payments", "groups", "users", "create"].forEach((t) => {
    document.getElementById(`admin-tab-${t}`).style.display = t === name ? (t === "create" ? "grid" : "block") : "none";
  });
}

async function markPaid(id) {
  await api(`/api/admin/payments/${id}/pay`, { method: "PATCH" });
  showToast("To'lov tasdiqlandi!");
  await loadAdminDashboard();
}

async function createUser(e) {
  e.preventDefault();
  try {
    await api("/api/admin/users", {
      method: "POST",
      body: JSON.stringify({
        full_name: document.getElementById("new-user-name").value,
        phone: document.getElementById("new-user-phone").value,
        password: document.getElementById("new-user-pass").value,
        role: document.getElementById("new-user-role").value,
      }),
    });
    showToast("Foydalanuvchi qo'shildi!");
    e.target.reset();
    await loadAdminDashboard();
  } catch (err) {
    showToast(err.message, true);
  }
}

async function createCourse(e) {
  e.preventDefault();
  try {
    await api("/api/admin/courses", {
      method: "POST",
      body: JSON.stringify({
        title: document.getElementById("new-course-title").value,
        monthly_price: Number(document.getElementById("new-course-price").value),
        duration_months: Number(document.getElementById("new-course-months").value),
        description: document.getElementById("new-course-desc").value,
      }),
    });
    showToast("Kurs yaratildi!");
    e.target.reset();
    await loadAdminDashboard();
  } catch (err) {
    showToast(err.message, true);
  }
}

// ---------------- TEACHER ----------------
async function loadTeacherDashboard() {
  const [groups, overview] = await Promise.all([
    api("/api/teacher/groups"),
    api("/api/teacher/overview"),
  ]);
  document.getElementById("teacher-stats").innerHTML = `
    <div class="stat-card"><div class="label">Guruhlar</div><div class="val">${overview.groups_count}</div></div>
    <div class="stat-card"><div class="label">O'quvchilar</div><div class="val">${overview.students_count}</div></div>
    <div class="stat-card"><div class="label">Davomat yozuvlari</div><div class="val">${overview.attendance_records}</div></div>
    <div class="stat-card"><div class="label">Baholar</div><div class="val">${overview.grade_records}</div></div>
  `;
  const box = document.getElementById("teacher-groups-list");
  box.innerHTML = groups
    .map(
      (g) => `
    <button class="btn btn-outline" onclick="selectTeacherGroup(${g.id}, '${g.name}')">
      📚 ${g.name} (${g.students_count} ta)
    </button>`
    )
    .join("");
  if (groups.length && !selectedGroupId) {
    await selectTeacherGroup(groups[0].id, groups[0].name);
  } else if (selectedGroupId) {
    const g = groups.find((x) => x.id === selectedGroupId);
    if (g) await selectTeacherGroup(g.id, g.name);
  }
}

async function selectTeacherGroup(groupId, groupName) {
  selectedGroupId = groupId;
  const today = new Date().toISOString().slice(0, 10);
  document.getElementById("teacher-students-card").style.display = "block";
  document.getElementById("selected-group-title").innerText = `${groupName} — Bugungi davomat va baholar`;
  document.getElementById("today-date-label").innerText = today;

  const students = await api(`/api/teacher/groups/${groupId}/students?target_date=${today}`);
  document.getElementById("teacher-students-list").innerHTML = students
    .map(
      (s) => `
    <div class="item-row">
      <div>
        <strong>${s.full_name}</strong>
        <div class="muted">O'rtacha ball: ${s.avg_score ?? "—"} | 🪙 ${s.coins} coin | Holat: <span class="badge badge-${s.today_status}">${s.today_status}</span></div>
      </div>
      <div class="demo-buttons" style="margin-top:0">
        <button class="btn btn-success btn-sm" onclick="markAtt(${groupId}, ${s.id}, 'present')">Keldi</button>
        <button class="btn btn-warning btn-sm" onclick="markAtt(${groupId}, ${s.id}, 'late')">Kechikdi</button>
        <button class="btn btn-danger btn-sm" onclick="markAtt(${groupId}, ${s.id}, 'absent')">Kelmadi</button>
        <button class="btn btn-outline btn-sm" onclick="promptGrade(${groupId}, ${s.id}, '${s.full_name}')">⭐ Baho</button>
        <button class="btn btn-primary btn-sm" onclick="promptCoins(${groupId}, ${s.id}, '${s.full_name}')">🪙 Coin</button>
      </div>
    </div>`
    )
    .join("");
}

async function markAtt(groupId, studentId, status) {
  const today = new Date().toISOString().slice(0, 10);
  await api("/api/teacher/attendance", {
    method: "POST",
    body: JSON.stringify({ group_id: groupId, student_id: studentId, date: today, status }),
  });
  showToast("Davomat saqlandi!");
  await loadTeacherDashboard();
}

async function promptGrade(groupId, studentId, name) {
  const title = prompt(`${name} uchun baho mavzusi:`, "Uy vazifasi");
  if (!title) return;
  const scoreStr = prompt("Ball (0 dan 100 gacha):", "90");
  const score = Number(scoreStr);
  if (isNaN(score) || score < 0 || score > 100) return showToast("Ball 0-100 oralig'ida bo'lishi kerak", true);
  const comment = prompt("Izoh (ixtiyoriy):", "Yaxshi harakat!") || "";

  await api("/api/teacher/grades", {
    method: "POST",
    body: JSON.stringify({ group_id: groupId, student_id: studentId, title, score, comment }),
  });
  showToast("Baho qo'shildi!");
  await loadTeacherDashboard();
}

async function promptCoins(groupId, studentId, name) {
  const amountStr = prompt(`${name} uchun coin miqdori (manfiy qiymat ayrish uchun):`, "5");
  const amount = Number(amountStr);
  if (!amountStr || !Number.isInteger(amount) || amount < -100 || amount > 100) {
    return showToast("Coin miqdori -100 dan 100 gacha butun son bo'lishi kerak", true);
  }
  const reason = prompt("Coin sababini yozing:", "Faol ishtirok uchun") || "";
  if (reason.trim().length < 2) return showToast("Coin sababi kamida 2 belgidan iborat bo'lishi kerak", true);

  try {
    const res = await api("/api/teacher/coins", {
      method: "POST",
      body: JSON.stringify({ group_id: groupId, student_id: studentId, amount, reason }),
    });
    showToast(`PDP Coin yangilandi: ${res.coins} coin`);
    await loadTeacherDashboard();
  } catch (err) {
    showToast(err.message, true);
  }
}

// ---------------- STUDENT & PARENT RENDER ----------------
function renderStudentReportHTML(rep) {
  const groupsHtml = rep.groups
    .map(
      (g) => `
    <div class="item-row">
      <div><strong>${g.name}</strong> — ${g.course_title}<div class="muted">${g.teacher_name} | ${g.schedule_text} (${g.room})</div></div>
    </div>`
    )
    .join("");

  const gradesHtml = rep.grades
    .map(
      (gr) => `
    <div class="item-row">
      <div><strong>${gr.title}</strong> <span class="muted">(${gr.group_name})</span><div class="muted">${gr.comment || ""} • ${gr.created_at}</div></div>
      <span class="badge">${gr.score} ball</span>
    </div>`
    )
    .join("");

  const attHtml = rep.attendances
    .slice(0, 8)
    .map(
      (a) => `
    <div class="item-row">
      <div><strong>${a.date}</strong> <span class="muted">(${a.group_name})</span></div>
      <span class="badge badge-${a.status}">${a.status}</span>
    </div>`
    )
    .join("");

  const payHtml = rep.payments
    .map(
      (p) => `
    <div class="item-row">
      <div><strong>${p.month_label}</strong> — ${p.group_name}<div>${formatMoney(p.amount)}</div></div>
      <span class="badge badge-${p.status}">${p.status === "paid" ? "To'langan" : "To'lanmagan"}</span>
    </div>`
    )
    .join("");

  const coinHtml = rep.coin_transactions
    .map(
      (tx) => `
    <div class="item-row">
      <div><strong>${tx.reason}</strong> <span class="muted">(${tx.group_name || "Umumiy"})</span><div class="muted">${tx.created_at}</div></div>
      <span class="badge">${tx.amount > 0 ? "+" : ""}${tx.amount} 🪙</span>
    </div>`
    )
    .join("");

  return `
    <div class="stats-grid">
      <div class="stat-card"><div class="label">Guruhlar</div><div class="val">${rep.groups.length}</div></div>
      <div class="stat-card"><div class="label">Davomat</div><div class="val">${rep.attendance_rate}%</div></div>
      <div class="stat-card"><div class="label">O'rtacha ball</div><div class="val">${rep.average_grade ?? "—"}</div></div>
      <div class="stat-card"><div class="label">PDP Coin</div><div class="val">${rep.coins ?? 0} 🪙</div></div>
    </div>
    <div class="grid-2">
      <div class="card"><h3>📚 Guruhlar</h3><div class="stack">${groupsHtml || "<p class='muted'>Guruh yo'q</p>"}</div></div>
      <div class="card"><h3>⭐ Baholar</h3><div class="stack">${gradesHtml || "<p class='muted'>Baho yo'q</p>"}</div></div>
      <div class="card"><h3>📅 So'nggi davomat</h3><div class="stack">${attHtml || "<p class='muted'>Ma'lumot yo'q</p>"}</div></div>
      <div class="card"><h3>💳 To'lovlar</h3><div class="stack">${payHtml || "<p class='muted'>To'lovlar yo'q</p>"}</div></div>
      <div class="card"><h3>🪙 PDP Coin harakati</h3><div class="stack">${coinHtml || "<p class='muted'>Coin tarixi yo'q</p>"}</div></div>
    </div>
  `;
}

async function loadStudentDashboard() {
  const rep = await api("/api/student/dashboard");
  document.getElementById("student-content").innerHTML = renderStudentReportHTML(rep);
}

async function loadParentDashboard() {
  const data = await api("/api/parent/dashboard");
  if (!data.children.length) {
    document.getElementById("parent-content").innerHTML = `<div class="card"><p class="muted">Sizga hali farzand biriktirilmagan.</p></div>`;
    return;
  }
  document.getElementById("parent-content").innerHTML = data.children
    .map(
      (child) => `
    <div class="card">
      <h3>👨‍🎓 Farzandingiz: ${child.student.full_name}</h3>
      ${renderStudentReportHTML(child)}
    </div>`
    )
    .join("");
}

// ---------------- INIT ----------------
(async function init() {
  await loadPublicCourses();
  if (tg && tg.initData && !authToken) {
    try {
      const res = await api("/api/auth/telegram", {
        method: "POST",
        body: JSON.stringify({ init_data: tg.initData }),
      });
      authToken = res.access_token;
      localStorage.setItem("edu_token", authToken);
      currentUser = res.user;
      return openDashboard();
    } catch (_) {}
  }
  if (authToken) {
    try {
      currentUser = await api("/api/auth/me");
      return openDashboard();
    } catch (_) {
      logout();
    }
  }
})();
