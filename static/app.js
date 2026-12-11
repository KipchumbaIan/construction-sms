let token = localStorage.getItem("csms_token") || null;
let currentUser = null;
let sitesCache = [];
let employeesCache = [];
let materialsCache = [];
let attendanceSheetRows = [];

function formatKES(amount) {
  const num = Number(amount || 0);
  return "KES " + num.toLocaleString("en-KE", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

async function apiFetch(path, options = {}) {
  const headers = Object.assign({}, options.headers || {});
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  if (options.body && !(options.body instanceof FormData) && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  const res = await fetch(path, Object.assign({}, options, { headers }));
  if (res.status === 401) {
    logout();
    throw new Error("Session expired. Please sign in again.");
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || `Request failed (${res.status})`);
  }
  return data;
}

function toggleModal(id, show = null) {
  const el = document.getElementById(id);
  if (!el) return;
  const shouldShow = show !== null ? show : el.classList.contains("hidden");
  el.classList.toggle("hidden", !shouldShow);
  el.classList.toggle("flex", shouldShow);
}

function switchTab(tabName) {
  document.querySelectorAll("main > section").forEach(sec => sec.classList.add("hidden"));
  const target = document.getElementById(`tab-${tabName}`);
  if (target) target.classList.remove("hidden");

  document.querySelectorAll(".nav-btn").forEach(btn => {
    const active = btn.dataset.tab === tabName;
    btn.classList.toggle("text-amber-600", active);
    btn.classList.toggle("font-bold", active);
    btn.classList.toggle("text-slate-600", !active);
  });

  if (tabName === "dashboard") loadDashboard();
  if (tabName === "attendance") loadAttendanceSheet();
  if (tabName === "employees") loadEmployees();
  if (tabName === "payroll") loadPayrollReport();
  if (tabName === "materials") loadMaterials();
}

function setDefaultDates() {
  const today = new Date().toISOString().slice(0, 10);
  const monthStart = today.slice(0, 8) + "01";
  const attDate = document.getElementById("att-date");
  const empJoined = document.getElementById("emp-joined");
  const siteStart = document.getElementById("site-start");
  const txDate = document.getElementById("tx-date");
  const payStart = document.getElementById("pay-start");
  const payEnd = document.getElementById("pay-end");

  if (attDate && !attDate.value) attDate.value = today;
  if (empJoined && !empJoined.value) empJoined.value = today;
  if (siteStart && !siteStart.value) siteStart.value = today;
  if (txDate && !txDate.value) txDate.value = today;
  if (payStart && !payStart.value) payStart.value = monthStart;
  if (payEnd && !payEnd.value) payEnd.value = today;
}

document.getElementById("login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const errEl = document.getElementById("login-error");
  errEl.classList.add("hidden");
  try {
    const username = document.getElementById("login-username").value.trim();
    const password = document.getElementById("login-password").value;
    const res = await fetch("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Login failed");
    token = data.access_token;
    localStorage.setItem("csms_token", token);
    await initSession();
  } catch (err) {
    errEl.textContent = err.message;
    errEl.classList.remove("hidden");
  }
});

function logout() {
  token = null;
  currentUser = null;
  localStorage.removeItem("csms_token");
  document.getElementById("app-shell").classList.add("hidden");
  document.getElementById("login-view").classList.remove("hidden");
}

async function initSession() {
  currentUser = await apiFetch("/api/auth/me");
  document.getElementById("login-view").classList.add("hidden");
  document.getElementById("app-shell").classList.remove("hidden");
  document.getElementById("user-badge").textContent = `${currentUser.full_name} (${currentUser.role})`;

  const btnNewSite = document.getElementById("btn-new-site");
  if (btnNewSite) {
    btnNewSite.classList.toggle("hidden", currentUser.role !== "admin");
  }

  setDefaultDates();
  await loadSites();
  switchTab("dashboard");
}

async function loadSites() {
  sitesCache = await apiFetch("/api/sites");
  const siteSelectors = ["att-site", "emp-site", "dept-site", "mat-site"];
  siteSelectors.forEach(id => {
    const sel = document.getElementById(id);
    if (!sel) return;
    const prev = sel.value;
    sel.innerHTML = sitesCache.map(s => `<option value="${s.id}">${s.name}</option>`).join("");
    if (prev && sitesCache.some(s => String(s.id) === String(prev))) {
      sel.value = prev;
    }
  });

  const empFilterSite = document.getElementById("emp-filter-site");
  if (empFilterSite) {
    const prev = empFilterSite.value;
    empFilterSite.innerHTML = `<option value="">All Sites</option>` + sitesCache.map(s => `<option value="${s.id}">${s.name}</option>`).join("");
    if (prev) empFilterSite.value = prev;
  }

  const paySite = document.getElementById("pay-site");
  if (paySite) {
    const prev = paySite.value;
    paySite.innerHTML = `<option value="">All Accessible Sites</option>` + sitesCache.map(s => `<option value="${s.id}">${s.name}</option>`).join("");
    if (prev) paySite.value = prev;
  }

  populateModalDepts();
  populateFilterDepts();
}

function populateModalDepts(selectedDeptId = null) {
  const siteId = Number(document.getElementById("emp-site")?.value);
  const deptSel = document.getElementById("emp-dept");
  if (!deptSel) return;
  const site = sitesCache.find(s => s.id === siteId);
  const depts = site ? site.departments : [];
  deptSel.innerHTML = depts.map(d => `<option value="${d.id}">${d.name}</option>`).join("");
  if (selectedDeptId) deptSel.value = String(selectedDeptId);
}

function populateFilterDepts() {
  const siteId = Number(document.getElementById("emp-filter-site")?.value);
  const deptSel = document.getElementById("emp-filter-dept");
  if (!deptSel) return;
  const depts = siteId
    ? (sitesCache.find(s => s.id === siteId)?.departments || [])
    : sitesCache.flatMap(s => s.departments || []);
  deptSel.innerHTML = `<option value="">All Departments</option>` + depts.map(d => `<option value="${d.id}">${d.name}</option>`).join("");
}

async function loadDashboard() {
  const data = await apiFetch("/api/sites/dashboard/summary");
  const cardsEl = document.getElementById("dashboard-cards");
  if (!data.sites.length) {
    cardsEl.innerHTML = `<div class="bg-white rounded-xl p-4 text-sm text-slate-500">No sites available. Click "+ Add Site" to create one.</div>`;
  } else {
    cardsEl.innerHTML = data.sites.map(s => {
      const safeName = s.site_name.replace(/\\/g, "\\\\").replace(/'/g, "\\'");
      const removeBtn = currentUser && currentUser.role === "admin"
        ? `<button type="button" onclick="deleteSite(${s.site_id}, '${safeName}')" class="text-xs font-semibold text-red-600 hover:bg-red-50 border border-red-200 px-2.5 py-1 rounded-lg">Delete Site</button>`
        : "";
      const lowStockBadge = s.low_stock_count > 0
        ? `<div class="mt-2 text-xs bg-red-50 text-red-700 border border-red-200 rounded-lg px-2.5 py-1.5">
             Low stock (${s.low_stock_count}): ${s.low_stock_names.join(", ")}
           </div>`
        : `<div class="mt-2 text-xs text-emerald-700">Stock levels healthy</div>`;

      return `
        <div class="bg-white rounded-xl shadow-sm p-4 space-y-2 border border-slate-100">
          <div class="flex items-start justify-between gap-2">
            <div>
              <h3 class="font-bold text-base text-slate-900">${s.site_name}</h3>
              <p class="text-xs text-slate-500">${s.location}</p>
            </div>
            <div class="flex items-center gap-2">
              <span class="text-xs uppercase font-semibold px-2 py-0.5 rounded bg-slate-100 text-slate-700">${s.status}</span>
              ${removeBtn}
            </div>
          </div>
          <div class="grid grid-cols-3 gap-2 pt-2 text-center bg-slate-50 rounded-lg p-2">
            <div>
              <div class="text-[11px] text-slate-500">Active Staff</div>
              <div class="font-bold text-sm">${s.active_employees}</div>
            </div>
            <div>
              <div class="text-[11px] text-slate-500">Today Present</div>
              <div class="font-bold text-sm text-emerald-700">${s.present_today}/${s.marked_today}</div>
            </div>
            <div>
              <div class="text-[11px] text-slate-500">MTD Wages</div>
              <div class="font-bold text-xs text-amber-700">${formatKES(s.wages_payable_mtd)}</div>
            </div>
          </div>
          ${lowStockBadge}
        </div>
      `;
    }).join("");
  }

  const auditEl = document.getElementById("audit-list");
  auditEl.innerHTML = data.audit_logs.length
    ? data.audit_logs.map(a => `
        <div class="py-1.5 flex items-center justify-between gap-2">
          <span><strong class="text-slate-800">${a.actor}</strong> — ${a.details}</span>
          <span class="text-[11px] text-slate-400 shrink-0">${a.timestamp}</span>
        </div>
      `).join("")
    : `<div class="py-2 text-slate-400">No recent audit entries.</div>`;
}

async function submitSite(e) {
  e.preventDefault();
  try {
    await apiFetch("/api/sites", {
      method: "POST",
      body: JSON.stringify({
        name: document.getElementById("site-name").value.trim(),
        location: document.getElementById("site-loc").value.trim(),
        start_date: document.getElementById("site-start").value,
        status: "active",
      }),
    });
    e.target.reset();
    setDefaultDates();
    toggleModal("modal-site", false);
    await loadSites();
    await loadDashboard();
  } catch (err) {
    alert(err.message);
  }
}

async function deleteSite(siteId, siteName) {
  if (!confirm(`Delete site "${siteName}"? This will permanently remove the site along with its workers, attendance, payroll history, and inventory.`)) {
    return;
  }
  try {
    await apiFetch(`/api/sites/${siteId}`, { method: "DELETE" });
    await loadSites();
    await loadDashboard();
  } catch (err) {
    alert(err.message);
  }
}

async function submitDept(e) {
  e.preventDefault();
  try {
    await apiFetch("/api/sites/departments", {
      method: "POST",
      body: JSON.stringify({
        site_id: Number(document.getElementById("dept-site").value),
        name: document.getElementById("dept-name").value.trim(),
      }),
    });
    e.target.reset();
    toggleModal("modal-dept", false);
    await loadSites();
  } catch (err) {
    alert(err.message);
  }
}

async function loadAttendanceSheet() {
  const siteId = document.getElementById("att-site").value;
  const sheetDate = document.getElementById("att-date").value;
  if (!siteId || !sheetDate) return;
  try {
    const data = await apiFetch(`/api/attendance/sheet?site_id=${siteId}&sheet_date=${sheetDate}`);
    attendanceSheetRows = data.employees || [];
    renderAttendanceRows();
  } catch (err) {
    alert(err.message);
  }
}

function renderAttendanceRows() {
  const container = document.getElementById("att-rows");
  if (!attendanceSheetRows.length) {
    container.innerHTML = `<div class="bg-white rounded-xl p-4 text-sm text-slate-500">No workers found for this site.</div>`;
    return;
  }
  container.innerHTML = attendanceSheetRows.map((r, idx) => `
    <div class="bg-white rounded-xl shadow-sm p-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
      <div>
        <div class="font-semibold text-sm">${r.full_name} <span class="text-xs font-normal text-slate-500">(${r.job_role} · ${r.department_name})</span></div>
        <div class="text-xs text-slate-500">Rate: ${formatKES(r.daily_wage_rate)}/day</div>
      </div>
      <div class="flex flex-wrap items-center gap-2">
        <select onchange="attendanceSheetRows[${idx}].status = this.value" class="border rounded-lg px-2.5 py-1.5 text-sm bg-white">
          <option value="Present" ${r.status === "Present" ? "selected" : ""}>Present</option>
          <option value="Half-day" ${r.status === "Half-day" ? "selected" : ""}>Half-day</option>
          <option value="Absent" ${r.status === "Absent" ? "selected" : ""}>Absent</option>
        </select>
        <input type="number" step="0.5" min="0" max="16" value="${r.overtime_hours}"
          onchange="attendanceSheetRows[${idx}].overtime_hours = Number(this.value || 0)"
          placeholder="OT hrs" class="w-20 border rounded-lg px-2 py-1.5 text-sm" />
        <input type="text" value="${r.notes || ""}"
          onchange="attendanceSheetRows[${idx}].notes = this.value"
          placeholder="Notes" class="w-32 border rounded-lg px-2 py-1.5 text-sm" />
      </div>
    </div>
  `).join("");
}

function markAllPresent() {
  attendanceSheetRows = attendanceSheetRows.map(r => Object.assign({}, r, { status: "Present" }));
  renderAttendanceRows();
}

async function saveAttendance() {
  const siteId = Number(document.getElementById("att-site").value);
  const sheetDate = document.getElementById("att-date").value;
  const mult = Number(document.getElementById("att-ot-mult").value || 1.5);
  try {
    const res = await apiFetch("/api/attendance/sheet", {
      method: "POST",
      body: JSON.stringify({
        site_id: siteId,
        date: sheetDate,
        overtime_multiplier: mult,
        records: attendanceSheetRows.map(r => ({
          employee_id: r.employee_id,
          status: r.status,
          overtime_hours: r.overtime_hours,
          notes: r.notes || null,
        })),
      }),
    });
    alert(`Attendance saved (${res.created} new, ${res.updated} updated).`);
    await loadAttendanceSheet();
  } catch (err) {
    alert(err.message);
  }
}

async function loadEmployees() {
  populateFilterDepts();
  const params = new URLSearchParams();
  const search = document.getElementById("emp-search")?.value.trim();
  const siteId = document.getElementById("emp-filter-site")?.value;
  const deptId = document.getElementById("emp-filter-dept")?.value;
  if (search) params.set("search", search);
  if (siteId) params.set("site_id", siteId);
  if (deptId) params.set("department_id", deptId);

  employeesCache = await apiFetch(`/api/employees?${params.toString()}`);
  const listEl = document.getElementById("emp-list");
  listEl.innerHTML = employeesCache.length
    ? employeesCache.map(emp => `
        <div class="bg-white rounded-xl shadow-sm p-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div>
            <div class="font-semibold text-sm">${emp.full_name} <span class="text-xs font-normal text-slate-500">· ID: ${emp.national_id}</span></div>
            <div class="text-xs text-slate-500">${emp.job_role} · ${emp.site_name} (${emp.department_name}) · ${emp.phone}</div>
            <div class="text-xs font-semibold text-amber-700 mt-0.5">${formatKES(emp.daily_wage_rate)} / day</div>
          </div>
          <div class="flex gap-2">
            <button onclick="openEmployeeModal(${emp.id})" class="text-xs bg-slate-100 hover:bg-slate-200 px-3 py-1.5 rounded-lg">Edit</button>
            <button onclick="removeEmployee(${emp.id}, '${emp.full_name.replace(/'/g, "\\'")}')" class="text-xs text-red-600 hover:bg-red-50 px-3 py-1.5 rounded-lg">Remove</button>
          </div>
        </div>
      `).join("")
    : `<div class="bg-white rounded-xl p-4 text-sm text-slate-500">No workers match the filter.</div>`;
}

function openEmployeeModal(empId = null) {
  const form = document.querySelector("#modal-emp form");
  form.reset();
  setDefaultDates();
  document.getElementById("emp-edit-id").value = "";
  document.getElementById("emp-nid").disabled = false;

  if (empId) {
    const emp = employeesCache.find(e => e.id === empId);
    if (!emp) return;
    document.getElementById("modal-emp-title").textContent = "Edit Worker / Wage";
    document.getElementById("emp-edit-id").value = emp.id;
    document.getElementById("emp-name").value = emp.full_name;
    document.getElementById("emp-nid").value = emp.national_id;
    document.getElementById("emp-nid").disabled = true;
    document.getElementById("emp-phone").value = emp.phone;
    document.getElementById("emp-role").value = emp.job_role;
    document.getElementById("emp-site").value = String(emp.site_id);
    populateModalDepts(emp.department_id);
    document.getElementById("emp-wage").value = emp.daily_wage_rate;
  } else {
    document.getElementById("modal-emp-title").textContent = "Add Worker";
    populateModalDepts();
  }
  toggleModal("modal-emp", true);
}

async function submitEmployeeForm(e) {
  e.preventDefault();
  const editId = document.getElementById("emp-edit-id").value;
  try {
    if (editId) {
      await apiFetch(`/api/employees/${editId}`, {
        method: "PATCH",
        body: JSON.stringify({
          full_name: document.getElementById("emp-name").value.trim(),
          phone: document.getElementById("emp-phone").value.trim(),
          job_role: document.getElementById("emp-role").value.trim(),
          site_id: Number(document.getElementById("emp-site").value),
          department_id: Number(document.getElementById("emp-dept").value),
          daily_wage_rate: Number(document.getElementById("emp-wage").value),
          effective_from: document.getElementById("emp-joined").value,
        }),
      });
    } else {
      await apiFetch("/api/employees", {
        method: "POST",
        body: JSON.stringify({
          full_name: document.getElementById("emp-name").value.trim(),
          national_id: document.getElementById("emp-nid").value.trim(),
          phone: document.getElementById("emp-phone").value.trim(),
          job_role: document.getElementById("emp-role").value.trim(),
          site_id: Number(document.getElementById("emp-site").value),
          department_id: Number(document.getElementById("emp-dept").value),
          daily_wage_rate: Number(document.getElementById("emp-wage").value),
          date_joined: document.getElementById("emp-joined").value,
        }),
      });
    }
    toggleModal("modal-emp", false);
    await loadEmployees();
  } catch (err) {
    alert(err.message);
  }
}

async function removeEmployee(empId, name) {
  if (!confirm(`Remove ${name} from active roster?`)) return;
  try {
    await apiFetch(`/api/employees/${empId}`, { method: "DELETE" });
    await loadEmployees();
  } catch (err) {
    alert(err.message);
  }
}

async function loadPayrollReport() {
  const start = document.getElementById("pay-start").value;
  const end = document.getElementById("pay-end").value;
  const siteId = document.getElementById("pay-site").value;
  if (!start || !end) return;

  const params = new URLSearchParams({ start_date: start, end_date: end });
  if (siteId) params.set("site_id", siteId);

  try {
    const data = await apiFetch(`/api/payroll/report?${params.toString()}`);
    const out = document.getElementById("payroll-output");
    out.innerHTML = `
      <div class="bg-white rounded-xl shadow-sm p-4 flex items-center justify-between">
        <div>
          <div class="text-xs text-slate-500">Period: ${data.start_date} to ${data.end_date}</div>
          <div class="text-lg font-bold text-slate-900">Grand Total Payable</div>
        </div>
        <div class="text-xl font-bold text-amber-700">${formatKES(data.grand_total_kes)}</div>
      </div>
      <div class="bg-white rounded-xl shadow-sm overflow-x-auto">
        <table class="w-full text-left text-xs">
          <thead class="bg-slate-50 border-b text-slate-600">
            <tr>
              <th class="p-3">Worker</th>
              <th class="p-3">Site / Dept</th>
              <th class="p-3">P / H / A</th>
              <th class="p-3">OT (h)</th>
              <th class="p-3 text-right">Total Pay</th>
            </tr>
          </thead>
          <tbody class="divide-y">
            ${data.employees.map(e => `
              <tr>
                <td class="p-3 font-medium">${e.full_name}<div class="text-[11px] text-slate-400">${e.national_id}</div></td>
                <td class="p-3">${e.site_name}<div class="text-[11px] text-slate-400">${e.department_name}</div></td>
                <td class="p-3">${e.days_present} / ${e.half_days} / ${e.absences}</td>
                <td class="p-3">${e.overtime_hours}</td>
                <td class="p-3 text-right font-semibold">${formatKES(e.total_pay)}</td>
              </tr>
            `).join("")}
          </tbody>
        </table>
      </div>
    `;
  } catch (err) {
    alert(err.message);
  }
}

async function downloadPayroll(fmt) {
  const start = document.getElementById("pay-start").value;
  const end = document.getElementById("pay-end").value;
  const siteId = document.getElementById("pay-site").value;
  const params = new URLSearchParams({ start_date: start, end_date: end });
  if (siteId) params.set("site_id", siteId);

  try {
    const res = await fetch(`/api/payroll/export/${fmt}?${params.toString()}`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!res.ok) throw new Error("Export failed");
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `payroll_${start}_${end}.${fmt}`;
    a.click();
    URL.revokeObjectURL(url);
  } catch (err) {
    alert(err.message);
  }
}

async function loadMaterials() {
  materialsCache = await apiFetch("/api/inventory");
  const listEl = document.getElementById("materials-list");
  listEl.innerHTML = materialsCache.length
    ? materialsCache.map(m => `
        <div class="bg-white rounded-xl shadow-sm p-4 border ${m.is_low_stock ? "border-red-300" : "border-slate-100"}">
          <div class="flex items-start justify-between gap-2">
            <div>
              <div class="font-bold text-sm">${m.name}</div>
              <div class="text-xs text-slate-500">${m.site_name}</div>
            </div>
            <span class="text-xs px-2 py-0.5 rounded font-semibold ${m.is_low_stock ? "bg-red-100 text-red-700" : "bg-emerald-100 text-emerald-700"}">
              ${m.is_low_stock ? "Low Stock" : "In Stock"}
            </span>
          </div>
          <div class="mt-2 text-lg font-bold">${m.quantity_in_stock} <span class="text-xs font-normal text-slate-500">${m.unit}</span></div>
          <div class="text-xs text-slate-400">Reorder alert at ${m.reorder_level} ${m.unit}</div>
        </div>
      `).join("")
    : `<div class="bg-white rounded-xl p-4 text-sm text-slate-500">No materials registered yet.</div>`;

  const txSel = document.getElementById("tx-material");
  if (txSel) {
    txSel.innerHTML = materialsCache.map(m => `<option value="${m.id}">${m.name} (${m.site_name} — ${m.quantity_in_stock} ${m.unit})</option>`).join("");
  }
}

async function submitMaterial(e) {
  e.preventDefault();
  try {
    await apiFetch("/api/inventory", {
      method: "POST",
      body: JSON.stringify({
        site_id: Number(document.getElementById("mat-site").value),
        name: document.getElementById("mat-name").value.trim(),
        unit: document.getElementById("mat-unit").value,
        quantity_in_stock: Number(document.getElementById("mat-stock").value),
        reorder_level: Number(document.getElementById("mat-reorder").value),
      }),
    });
    e.target.reset();
    setDefaultDates();
    toggleModal("modal-material", false);
    await loadMaterials();
  } catch (err) {
    alert(err.message);
  }
}

async function submitStockTx(e) {
  e.preventDefault();
  try {
    await apiFetch("/api/inventory/transactions", {
      method: "POST",
      body: JSON.stringify({
        material_id: Number(document.getElementById("tx-material").value),
        type: document.getElementById("tx-type").value,
        quantity: Number(document.getElementById("tx-qty").value),
        date: document.getElementById("tx-date").value,
        recipient_or_dept: document.getElementById("tx-dept").value.trim() || null,
        notes: document.getElementById("tx-notes").value.trim() || null,
      }),
    });
    e.target.reset();
    setDefaultDates();
    toggleModal("modal-stock-tx", false);
    await loadMaterials();
    await loadDashboard();
  } catch (err) {
    alert(err.message);
  }
}

if (token) {
  initSession().catch(() => logout());
}
const AUTO_REFRESH_MS = 15000;
let autoRefreshTimer = null;
let activeTabName = "dashboard";

function isAnyModalOpen() {
  return Array.from(document.querySelectorAll('[id^="modal-"]')).some(
    el => !el.classList.contains("hidden")
  );
}

async function refreshActiveTab(silent = false) {
  if (!token || !currentUser || document.hidden || isAnyModalOpen()) return;
  try {
    if (activeTabName === "dashboard") await loadDashboard();
    if (activeTabName === "attendance") await loadAttendanceSheet();
    if (activeTabName === "employees") await loadEmployees();
    if (activeTabName === "payroll") await loadPayrollReport();
    if (activeTabName === "materials") await loadMaterials();
  } catch (err) {
    if (!silent) console.warn("Auto-refresh skipped:", err.message);
  }
}

function startAutoRefresh() {
  stopAutoRefresh();
  autoRefreshTimer = setInterval(() => {
    refreshActiveTab(true);
  }, AUTO_REFRESH_MS);
}

function stopAutoRefresh() {
  if (autoRefreshTimer) {
    clearInterval(autoRefreshTimer);
    autoRefreshTimer = null;
  }
}

document.addEventListener("visibilitychange", () => {
  if (!document.hidden && token && currentUser) {
    refreshActiveTab(true);
  }
});
