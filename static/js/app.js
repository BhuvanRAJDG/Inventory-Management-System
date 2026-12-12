/**
 * Inventory Management System — Frontend Application Controller
 * Connects all UI views, forms, filters, charts, and Reports & Analytics
 * directly to the live Flask REST API.
 */

const state = {
  activeView: "dashboard",
  suppliers: [],
  products: [],
  reports: [],
};

const VIEW_META = {
  dashboard: {
    title: "Dashboard",
    subtitle: "Real-time stock valuation, reorder alerts, and transaction activity",
  },
  products: {
    title: "Products",
    subtitle: "Catalog management, pricing tiers, and stock thresholds",
  },
  suppliers: {
    title: "Suppliers",
    subtitle: "Vendor directory, catalog coverage, and procurement totals",
  },
  purchases: {
    title: "Purchases",
    subtitle: "Incoming inventory restocking with atomic stock increments",
  },
  sales: {
    title: "Sales & Transactions",
    subtitle: "Customer order processing with atomic commit and rollback protection",
  },
  reports: {
    title: "Reports & Analytics",
    subtitle: "Operational and financial business reports powered by live SQL analytics",
  },
};

function esc(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function formatINR(value) {
  const num = Number(value || 0);
  return `Rs. ${num.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

function todayISO() {
  return new Date().toISOString().slice(0, 10);
}

function showToast(message, type = "success") {
  const container = document.getElementById("toast-container");
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.textContent = message;
  container.appendChild(el);
  setTimeout(() => el.remove(), 4200);
}

async function api(url, options = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const data = await res.json();
  if (!res.ok || !data.ok) {
    throw new Error(data.error || `Request failed (${res.status})`);
  }
  return data;
}

/* -------------------------------------------------------------------------- */
/* Navigation & Modal                                                         */
/* -------------------------------------------------------------------------- */
function switchView(viewName) {
  state.activeView = viewName;
  document.querySelectorAll(".view").forEach((el) => el.classList.add("hidden"));
  document.getElementById(`view-${viewName}`).classList.remove("hidden");

  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === viewName);
  });

  const meta = VIEW_META[viewName];
  document.getElementById("page-title").textContent = meta.title;
  document.getElementById("page-subtitle").textContent = meta.subtitle;

  closeMobileSidebar();
  refreshActiveView();
}

function openMobileSidebar() {
  document.getElementById("sidebar").classList.add("open");
  document.getElementById("sidebar-backdrop").classList.remove("hidden");
}

function closeMobileSidebar() {
  document.getElementById("sidebar").classList.remove("open");
  document.getElementById("sidebar-backdrop").classList.add("hidden");
}

function openModal(title, htmlContent) {
  document.getElementById("modal-title").textContent = title;
  document.getElementById("modal-body").innerHTML = htmlContent;
  document.getElementById("modal-overlay").classList.remove("hidden");
}

function closeModal() {
  document.getElementById("modal-overlay").classList.add("hidden");
  document.getElementById("modal-body").innerHTML = "";
}

/* -------------------------------------------------------------------------- */
/* Bar Charts                                                                 */
/* -------------------------------------------------------------------------- */
function renderBarChart(containerId, items, labelKey, valueKey, formatFn, colorClass = "") {
  const el = document.getElementById(containerId);
  if (!items.length) {
    el.innerHTML = `<div class="info-box">No records available to chart.</div>`;
    return;
  }
  const maxVal = Math.max(...items.map((item) => Number(item[valueKey]) || 0), 1);
  el.innerHTML = items
    .map((item) => {
      const val = Number(item[valueKey]) || 0;
      const pct = Math.max((val / maxVal) * 100, 2);
      return `
        <div class="bar-row">
          <div class="bar-label" title="${esc(item[labelKey])}">${esc(item[labelKey])}</div>
          <div class="bar-track">
            <div class="bar-fill ${colorClass}" style="width: ${pct.toFixed(1)}%"></div>
          </div>
          <div class="bar-val">${esc(formatFn(val))}</div>
        </div>
      `;
    })
    .join("");
}

/* -------------------------------------------------------------------------- */
/* Dashboard                                                                  */
/* -------------------------------------------------------------------------- */
async function loadDashboard() {
  const data = await api("/api/dashboard");
  document.getElementById("engine-label").textContent = data.engine.toUpperCase();

  const k = data.kpis;
  const kpis = [
    { label: "Total Products", value: k.total_products, meta: `${k.total_suppliers} active suppliers` },
    { label: "Stock Units", value: k.total_stock_units, meta: `Avg price ${formatINR(k.avg_unit_price)}` },
    { label: "Inventory Value", value: formatINR(k.inventory_value), meta: "Current stock valuation" },
    { label: "Low-Stock Alerts", value: k.low_stock_count, meta: "Below reorder threshold", alert: k.low_stock_count > 0 },
    { label: "Sales Revenue", value: formatINR(k.total_sales_revenue), meta: `${k.total_units_sold} total units sold` },
    { label: "Unsold Items", value: k.unsold_products_count, meta: `Spend ${formatINR(k.total_purchase_spend)}` },
  ];

  document.getElementById("kpi-grid").innerHTML = kpis
    .map(
      (card) => `
      <div class="kpi-card ${card.alert ? "alert" : ""}">
        <div class="kpi-label">${esc(card.label)}</div>
        <div class="kpi-value">${esc(card.value)}</div>
        <div class="kpi-meta">${esc(card.meta)}</div>
      </div>`
    )
    .join("");

  renderBarChart("chart-top-products", data.top_products, "product_name", "total_qty_sold", (v) => `${v} units`);
  renderBarChart("chart-supplier-spend", data.supplier_spend, "supplier_name", "total_purchase_value", formatINR, "emerald");

  const lowWrap = document.getElementById("dashboard-low-stock");
  if (!data.low_stock_items.length) {
    lowWrap.innerHTML = `<div class="info-box">All catalog items are above reorder thresholds.</div>`;
  } else {
    lowWrap.innerHTML = `
      <table>
        <thead>
          <tr>
            <th>ID</th><th>Product</th><th class="num">Stock</th><th class="num">Reorder</th>
            <th class="num">Shortfall</th><th>Supplier</th><th>Phone</th><th>Action</th>
          </tr>
        </thead>
        <tbody>
          ${data.low_stock_items
            .map(
              (r) => `
            <tr>
              <td class="num">${r.product_id}</td>
              <td><strong>${esc(r.product_name)}</strong></td>
              <td class="num"><span class="badge badge-low">${r.stock_qty}</span></td>
              <td class="num">${r.reorder_level}</td>
              <td class="num"><strong>-${r.stock_shortfall}</strong></td>
              <td>${esc(r.supplier_name)}</td>
              <td>${esc(r.supplier_phone)}</td>
              <td>
                <button class="btn btn-secondary btn-sm" onclick="quickRestock(${r.product_id}, ${Math.max(r.stock_shortfall + 5, 10)})">
                  Restock
                </button>
              </td>
            </tr>`
            )
            .join("")}
        </tbody>
      </table>
    `;
  }

  document.getElementById("dashboard-recent-sales").innerHTML = data.recent_sales.length
    ? `<table>
        <thead><tr><th>ID</th><th>Product</th><th class="num">Qty</th><th class="num">Total</th><th>Date</th></tr></thead>
        <tbody>
          ${data.recent_sales
            .map(
              (s) => `<tr>
                <td class="num">${s.sale_id}</td>
                <td>${esc(s.product_name)}</td>
                <td class="num">${s.qty}</td>
                <td class="num">${formatINR(s.line_total)}</td>
                <td>${esc(s.sale_date)}</td>
              </tr>`
            )
            .join("")}
        </tbody>
      </table>`
    : `<div class="info-box">No sales recorded yet.</div>`;

  document.getElementById("dashboard-recent-purchases").innerHTML = data.recent_purchases.length
    ? `<table>
        <thead><tr><th>ID</th><th>Product</th><th class="num">Qty</th><th class="num">Cost</th><th>Date</th></tr></thead>
        <tbody>
          ${data.recent_purchases
            .map(
              (p) => `<tr>
                <td class="num">${p.purchase_id}</td>
                <td>${esc(p.product_name)}</td>
                <td class="num">${p.qty}</td>
                <td class="num">${formatINR(p.line_total)}</td>
                <td>${esc(p.purchase_date)}</td>
              </tr>`
            )
            .join("")}
        </tbody>
      </table>`
    : `<div class="info-box">No purchases recorded yet.</div>`;
}

window.quickRestock = function (productId, suggestedQty) {
  switchView("purchases");
  setTimeout(() => {
    const sel = document.getElementById("pur-product");
    sel.value = String(productId);
    document.getElementById("pur-qty").value = String(suggestedQty);
    updatePurchasePreview();
  }, 150);
};

/* -------------------------------------------------------------------------- */
/* Products CRUD                                                              */
/* -------------------------------------------------------------------------- */
async function syncReferenceData() {
  const [supRes, prodRes] = await Promise.all([api("/api/suppliers"), api("/api/products")]);
  state.suppliers = supRes.items;
  state.products = prodRes.items;

  const supFilter = document.getElementById("prod-supplier-filter");
  const prevSup = supFilter.value;
  supFilter.innerHTML =
    `<option value="">All Suppliers</option>` +
    state.suppliers.map((s) => `<option value="${s.supplier_id}">${esc(s.name)}</option>`).join("");
  supFilter.value = prevSup;

  const productOptions = state.products
    .map((p) => `<option value="${p.product_id}">${esc(p.name)} (Stock: ${p.stock_qty} | ${formatINR(p.unit_price)})</option>`)
    .join("");
  const filterOptions =
    `<option value="">All Products</option>` +
    state.products.map((p) => `<option value="${p.product_id}">${esc(p.name)}</option>`).join("");

  const purProd = document.getElementById("pur-product");
  const saleProd = document.getElementById("sale-product");
  const purFilter = document.getElementById("pur-filter-product");
  const saleFilter = document.getElementById("sale-filter-product");

  const prevPurProd = purProd.value;
  const prevSaleProd = saleProd.value;
  const prevPurFilter = purFilter.value;
  const prevSaleFilter = saleFilter.value;

  purProd.innerHTML = productOptions;
  saleProd.innerHTML = productOptions;
  purFilter.innerHTML = filterOptions;
  saleFilter.innerHTML = filterOptions;

  if (prevPurProd) purProd.value = prevPurProd;
  if (prevSaleProd) saleProd.value = prevSaleProd;
  if (prevPurFilter) purFilter.value = prevPurFilter;
  if (prevSaleFilter) saleFilter.value = prevSaleFilter;
}

async function loadProducts() {
  await syncReferenceData();
  const params = new URLSearchParams();
  const search = document.getElementById("prod-search").value.trim();
  const supplierId = document.getElementById("prod-supplier-filter").value;
  const minPrice = document.getElementById("prod-min-price").value.trim();
  const maxPrice = document.getElementById("prod-max-price").value.trim();
  const lowOnly = document.getElementById("prod-low-stock").checked;

  if (search) params.set("search", search);
  if (supplierId) params.set("supplier_id", supplierId);
  if (minPrice) params.set("min_price", minPrice);
  if (maxPrice) params.set("max_price", maxPrice);
  if (lowOnly) params.set("low_stock", "1");

  const data = await api(`/api/products?${params.toString()}`);
  const wrap = document.getElementById("products-table");
  if (!data.items.length) {
    wrap.innerHTML = `<div class="info-box">No products matched your filter criteria.</div>`;
    return;
  }

  wrap.innerHTML = `
    <table>
      <thead>
        <tr>
          <th>ID</th><th>Product Name</th><th>Supplier</th><th class="num">Unit Price</th>
          <th class="num">Stock</th><th class="num">Reorder</th><th class="num">Sold</th>
          <th>Status</th><th>Actions</th>
        </tr>
      </thead>
      <tbody>
        ${data.items
          .map(
            (p) => `
          <tr>
            <td class="num">${p.product_id}</td>
            <td><strong>${esc(p.name)}</strong></td>
            <td>${esc(p.supplier_name)}</td>
            <td class="num">${formatINR(p.unit_price)}</td>
            <td class="num">${p.stock_qty}</td>
            <td class="num">${p.reorder_level}</td>
            <td class="num">${p.total_sold}</td>
            <td>${
              p.stock_shortfall > 0
                ? `<span class="badge badge-low">Low (-${p.stock_shortfall})</span>`
                : `<span class="badge badge-ok">Healthy</span>`
            }</td>
            <td class="action-cell">
              <button class="btn btn-secondary btn-sm" onclick="openProductModal(${p.product_id})">Edit</button>
              <button class="btn btn-danger-outline btn-sm" onclick="removeProduct(${p.product_id})">Delete</button>
            </td>
          </tr>`
          )
          .join("")}
      </tbody>
    </table>
  `;
}

window.openProductModal = function (productId = null) {
  const existing = productId ? state.products.find((p) => p.product_id === productId) : null;
  const supplierOpts = state.suppliers
    .map(
      (s) =>
        `<option value="${s.supplier_id}" ${existing && existing.supplier_id === s.supplier_id ? "selected" : ""}>${esc(s.name)}</option>`
    )
    .join("");

  openModal(
    existing ? `Edit Product #${existing.product_id}` : "Add New Product",
    `
    <form id="modal-product-form" class="form-stack">
      <div class="form-field">
        <label for="mp-name">Product Name</label>
        <input id="mp-name" class="input" required value="${esc(existing?.name || "")}" />
      </div>
      <div class="form-field">
        <label for="mp-supplier">Supplier</label>
        <select id="mp-supplier" class="input" required>${supplierOpts}</select>
      </div>
      <div class="form-row">
        <div class="form-field">
          <label for="mp-price">Unit Price (INR)</label>
          <input id="mp-price" type="number" step="0.01" min="0.01" class="input" required value="${existing ? existing.unit_price : "100.00"}" />
        </div>
        <div class="form-field">
          <label for="mp-stock">Stock Quantity</label>
          <input id="mp-stock" type="number" min="0" class="input" required value="${existing ? existing.stock_qty : 0}" />
        </div>
      </div>
      <div class="form-field">
        <label for="mp-reorder">Reorder Level</label>
        <input id="mp-reorder" type="number" min="0" class="input" required value="${existing ? existing.reorder_level : 10}" />
      </div>
      <div class="btn-row">
        <button type="submit" class="btn btn-primary">${existing ? "Save Changes" : "Create Product"}</button>
        <button type="button" class="btn btn-ghost" onclick="closeModal()">Cancel</button>
      </div>
    </form>
  `
  );

  document.getElementById("modal-product-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = {
      name: document.getElementById("mp-name").value,
      supplier_id: Number(document.getElementById("mp-supplier").value),
      unit_price: Number(document.getElementById("mp-price").value),
      stock_qty: Number(document.getElementById("mp-stock").value),
      reorder_level: Number(document.getElementById("mp-reorder").value),
    };
    try {
      if (existing) {
        await api(`/api/products/${existing.product_id}`, { method: "PUT", body: JSON.stringify(payload) });
        showToast("Product updated successfully.");
      } else {
        await api("/api/products", { method: "POST", body: JSON.stringify(payload) });
        showToast("Product created successfully.");
      }
      closeModal();
      await loadProducts();
    } catch (err) {
      showToast(err.message, "error");
    }
  });
};

window.removeProduct = async function (productId) {
  if (!confirm(`Delete product #${productId}? Products referenced by purchases or sales are protected.`)) return;
  try {
    await api(`/api/products/${productId}`, { method: "DELETE" });
    showToast("Product deleted.");
    await loadProducts();
  } catch (err) {
    showToast(err.message, "error");
  }
};

/* -------------------------------------------------------------------------- */
/* Suppliers CRUD                                                             */
/* -------------------------------------------------------------------------- */
async function loadSuppliers() {
  const search = document.getElementById("sup-search").value.trim();
  const params = search ? `?search=${encodeURIComponent(search)}` : "";
  const data = await api(`/api/suppliers${params}`);
  if (!search) state.suppliers = data.items;

  const wrap = document.getElementById("suppliers-table");
  if (!data.items.length) {
    wrap.innerHTML = `<div class="info-box">No suppliers found.</div>`;
    return;
  }

  wrap.innerHTML = `
    <table>
      <thead>
        <tr>
          <th>ID</th><th>Supplier Name</th><th>City</th><th>Phone</th>
          <th class="num">Products</th><th class="num">Purchase Spend</th><th>Actions</th>
        </tr>
      </thead>
      <tbody>
        ${data.items
          .map(
            (s) => `
          <tr>
            <td class="num">${s.supplier_id}</td>
            <td><strong>${esc(s.name)}</strong></td>
            <td>${esc(s.city)}</td>
            <td>${esc(s.phone)}</td>
            <td class="num">${s.product_count}</td>
            <td class="num">${formatINR(s.total_purchase_value)}</td>
            <td class="action-cell">
              <button class="btn btn-secondary btn-sm" onclick="openSupplierModal(${s.supplier_id})">Edit</button>
              <button class="btn btn-danger-outline btn-sm" onclick="removeSupplier(${s.supplier_id})">Delete</button>
            </td>
          </tr>`
          )
          .join("")}
      </tbody>
    </table>
  `;
}

window.openSupplierModal = function (supplierId = null) {
  const existing = supplierId ? state.suppliers.find((s) => s.supplier_id === supplierId) : null;
  openModal(
    existing ? `Edit Supplier #${existing.supplier_id}` : "Add New Supplier",
    `
    <form id="modal-supplier-form" class="form-stack">
      <div class="form-field">
        <label for="ms-name">Supplier Name</label>
        <input id="ms-name" class="input" required value="${esc(existing?.name || "")}" />
      </div>
      <div class="form-row">
        <div class="form-field">
          <label for="ms-city">City</label>
          <input id="ms-city" class="input" required value="${esc(existing?.city || "")}" />
        </div>
        <div class="form-field">
          <label for="ms-phone">Phone Number</label>
          <input id="ms-phone" class="input" required value="${esc(existing?.phone || "")}" />
        </div>
      </div>
      <div class="btn-row">
        <button type="submit" class="btn btn-primary">${existing ? "Save Changes" : "Create Supplier"}</button>
        <button type="button" class="btn btn-ghost" onclick="closeModal()">Cancel</button>
      </div>
    </form>
  `
  );

  document.getElementById("modal-supplier-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = {
      name: document.getElementById("ms-name").value,
      city: document.getElementById("ms-city").value,
      phone: document.getElementById("ms-phone").value,
    };
    try {
      if (existing) {
        await api(`/api/suppliers/${existing.supplier_id}`, { method: "PUT", body: JSON.stringify(payload) });
        showToast("Supplier updated.");
      } else {
        await api("/api/suppliers", { method: "POST", body: JSON.stringify(payload) });
        showToast("Supplier created.");
      }
      closeModal();
      await loadSuppliers();
    } catch (err) {
      showToast(err.message, "error");
    }
  });
};

window.removeSupplier = async function (supplierId) {
  if (!confirm(`Delete supplier #${supplierId}? Suppliers linked to products are protected.`)) return;
  try {
    await api(`/api/suppliers/${supplierId}`, { method: "DELETE" });
    showToast("Supplier deleted.");
    await loadSuppliers();
  } catch (err) {
    showToast(err.message, "error");
  }
};

/* -------------------------------------------------------------------------- */
/* Purchases                                                                  */
/* -------------------------------------------------------------------------- */
function updatePurchasePreview() {
  const pid = Number(document.getElementById("pur-product").value);
  const qty = Number(document.getElementById("pur-qty").value || 0);
  const product = state.products.find((p) => p.product_id === pid);
  const box = document.getElementById("pur-preview");
  if (!product) {
    box.textContent = "Select a product to preview stock impact.";
    return;
  }
  const newStock = product.stock_qty + Math.max(qty, 0);
  box.innerHTML = `Current stock: <strong>${product.stock_qty}</strong> &rarr; After purchase: <strong>${newStock}</strong> | Est. cost: <strong>${formatINR(qty * product.unit_price)}</strong>`;
}

async function loadPurchases() {
  await syncReferenceData();
  updatePurchasePreview();
  const filterPid = document.getElementById("pur-filter-product").value;
  const query = filterPid ? `?product_id=${encodeURIComponent(filterPid)}` : "";
  const data = await api(`/api/purchases${query}`);
  const wrap = document.getElementById("purchases-table");

  wrap.innerHTML = data.items.length
    ? `<table>
        <thead>
          <tr><th>ID</th><th>Product</th><th>Supplier</th><th class="num">Qty</th><th class="num">Total Cost</th><th>Date</th></tr>
        </thead>
        <tbody>
          ${data.items
            .map(
              (r) => `<tr>
                <td class="num">${r.purchase_id}</td>
                <td><strong>${esc(r.product_name)}</strong></td>
                <td>${esc(r.supplier_name)}</td>
                <td class="num">${r.qty}</td>
                <td class="num">${formatINR(r.total_cost)}</td>
                <td>${esc(r.purchase_date)}</td>
              </tr>`
            )
            .join("")}
        </tbody>
      </table>`
    : `<div class="info-box">No purchases found.</div>`;
}

/* -------------------------------------------------------------------------- */
/* Sales & Atomic Transactions                                                */
/* -------------------------------------------------------------------------- */
function updateSalePreview() {
  const pid = Number(document.getElementById("sale-product").value);
  const qty = Number(document.getElementById("sale-qty").value || 0);
  const product = state.products.find((p) => p.product_id === pid);
  const box = document.getElementById("sale-preview");
  if (!product) {
    box.textContent = "Select a product to preview available stock and order total.";
    return;
  }
  const remaining = product.stock_qty - qty;
  const statusHint = remaining < 0 ? `<span style="color:#dc2626"><strong>Exceeds stock</strong> (will trigger ROLLBACK)</span>` : `Remaining after sale: <strong>${remaining}</strong>`;
  box.innerHTML = `Available stock: <strong>${product.stock_qty}</strong> | ${statusHint} | Total: <strong>${formatINR(qty * product.unit_price)}</strong>`;
}

async function loadSales() {
  await syncReferenceData();
  updateSalePreview();
  const filterPid = document.getElementById("sale-filter-product").value;
  const query = filterPid ? `?product_id=${encodeURIComponent(filterPid)}` : "";
  const data = await api(`/api/sales${query}`);
  const wrap = document.getElementById("sales-table");

  wrap.innerHTML = data.items.length
    ? `<table>
        <thead>
          <tr><th>ID</th><th>Product</th><th>Supplier</th><th class="num">Qty</th><th class="num">Amount</th><th>Date</th></tr>
        </thead>
        <tbody>
          ${data.items
            .map(
              (r) => `<tr>
                <td class="num">${r.sale_id}</td>
                <td><strong>${esc(r.product_name)}</strong></td>
                <td>${esc(r.supplier_name)}</td>
                <td class="num">${r.qty}</td>
                <td class="num">${formatINR(r.total_amount)}</td>
                <td>${esc(r.sale_date)}</td>
              </tr>`
            )
            .join("")}
        </tbody>
      </table>`
    : `<div class="info-box">No sales found.</div>`;
}

async function submitSaleTransaction(qtyOverride = null) {
  const productId = Number(document.getElementById("sale-product").value);
  const qty = qtyOverride !== null ? qtyOverride : Number(document.getElementById("sale-qty").value);
  const saleDate = document.getElementById("sale-date").value;
  const banner = document.getElementById("sale-tx-result");

  try {
    const res = await api("/api/sales", {
      method: "POST",
      body: JSON.stringify({ product_id: productId, qty, sale_date: saleDate }),
    });
    banner.className = "tx-banner success";
    banner.classList.remove("hidden");
    banner.innerHTML = `<strong>COMMITTED:</strong> Sale #${res.sale.sale_id} recorded for ${res.sale.qty} unit(s). Stock updated from <strong>${res.initial_stock}</strong> to <strong>${res.updated_stock}</strong>.`;
    showToast("Sale committed atomically.");
    await loadSales();
  } catch (err) {
    banner.className = "tx-banner error";
    banner.classList.remove("hidden");
    banner.innerHTML = `<strong>ROLLED BACK:</strong> ${esc(err.message)}`;
    showToast(err.message, "error");
    await loadSales();
  }
}

/* -------------------------------------------------------------------------- */
/* Reports & Analytics                                                        */
/* -------------------------------------------------------------------------- */
function downloadReportCSV(report) {
  const header = report.columns.join(",");
  const lines = report.rows.map((row) =>
    report.columns
      .map((col) => {
        const val = String(row[col] ?? "").replaceAll('"', '""');
        return `"${val}"`;
      })
      .join(",")
  );
  const blob = new Blob([[header, ...lines].join("\n")], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `${report.id}.csv`;
  a.click();
  URL.revokeObjectURL(url);
}

async function loadReports() {
  const minPrice = Number(document.getElementById("rep-min-price").value || 200);
  const maxPrice = Number(document.getElementById("rep-max-price").value || 600);
  const data = await api(`/api/reports?min_price=${encodeURIComponent(minPrice)}&max_price=${encodeURIComponent(maxPrice)}`);
  state.reports = data.reports;

  const selector = document.getElementById("rep-selector");
  const prevSel = selector.value || "all";
  selector.innerHTML =
    `<option value="all">Show All 10 Business Reports</option>` +
    state.reports.map((r) => `<option value="${r.id}">${r.number}. ${esc(r.title)}</option>`).join("");
  selector.value = prevSel;

  const r3 = state.reports.find((r) => r.id === "product_sales_volume")?.rows || [];
  const r2 = state.reports.find((r) => r.id === "low_stock_alerts")?.rows || [];
  renderBarChart("rep-chart-sales", r3.slice(0, 6), "product_name", "total_qty_sold", (v) => `${v} units`);
  renderBarChart("rep-chart-shortfall", r2, "product_name", "stock_shortfall", (v) => `${v} short`, "crimson");

  renderReportsList();
}

function renderReportsList() {
  const selected = document.getElementById("rep-selector").value;
  const visible = selected === "all" ? state.reports : state.reports.filter((r) => r.id === selected);
  const container = document.getElementById("reports-container");

  container.innerHTML = visible
    .map((rep) => {
      const currencySet = new Set(rep.currency_columns || []);
      const tableHtml = rep.rows.length
        ? `<table>
            <thead>
              <tr>
                ${rep.columns
                  .map((col) => {
                    const isNum = rep.rows.every((r) => typeof r[col] === "number" || r[col] === null);
                    return `<th class="${isNum ? "num" : ""}">${esc(col.replaceAll("_", " "))}</th>`;
                  })
                  .join("")}
              </tr>
            </thead>
            <tbody>
              ${rep.rows
                .map(
                  (row) => `<tr>
                    ${rep.columns
                      .map((col) => {
                        const val = row[col];
                        if (currencySet.has(col)) return `<td class="num">${formatINR(val)}</td>`;
                        if (typeof val === "number") return `<td class="num">${val}</td>`;
                        return `<td>${esc(val)}</td>`;
                      })
                      .join("")}
                  </tr>`
                )
                .join("")}
            </tbody>
          </table>`
        : `<div class="info-box">No records matched this report.</div>`;

      return `
        <article class="card">
          <div class="card-header">
            <div>
              <h2>${rep.number}. ${esc(rep.title)}</h2>
              <p class="card-desc">${esc(rep.subtitle)} &bull; <strong>${rep.rows.length}</strong> record(s)</p>
            </div>
            <div class="btn-row">
              <button class="btn btn-secondary btn-sm" onclick="exportReport('${rep.id}')">Export CSV</button>
              <button class="btn btn-ghost btn-sm" onclick="toggleSql('sql-${rep.id}')">SQL</button>
            </div>
          </div>
          <div class="table-wrap">${tableHtml}</div>
          <pre id="sql-${rep.id}" class="report-sql hidden">${esc(rep.sql)}</pre>
        </article>
      `;
    })
    .join("");
}

window.exportReport = function (reportId) {
  const rep = state.reports.find((r) => r.id === reportId);
  if (rep) downloadReportCSV(rep);
};

window.toggleSql = function (elementId) {
  document.getElementById(elementId).classList.toggle("hidden");
};

/* -------------------------------------------------------------------------- */
/* View Refresh Dispatcher & Event Wiring                                     */
/* -------------------------------------------------------------------------- */
async function refreshActiveView() {
  try {
    if (state.activeView === "dashboard") await loadDashboard();
    else if (state.activeView === "products") await loadProducts();
    else if (state.activeView === "suppliers") await loadSuppliers();
    else if (state.activeView === "purchases") await loadPurchases();
    else if (state.activeView === "sales") await loadSales();
    else if (state.activeView === "reports") await loadReports();
  } catch (err) {
    showToast(err.message, "error");
  }
}

document.addEventListener("DOMContentLoaded", () => {
  document.getElementById("pur-date").value = todayISO();
  document.getElementById("sale-date").value = todayISO();

  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.dataset.view));
  });

  document.querySelectorAll("[data-jump]").forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.dataset.jump));
  });

  document.getElementById("btn-menu").addEventListener("click", openMobileSidebar);
  document.getElementById("sidebar-backdrop").addEventListener("click", closeMobileSidebar);
  document.getElementById("modal-close").addEventListener("click", closeModal);
  document.getElementById("modal-overlay").addEventListener("click", (e) => {
    if (e.target.id === "modal-overlay") closeModal();
  });

  document.getElementById("btn-quick-sale").addEventListener("click", () => switchView("sales"));
  document.getElementById("btn-quick-purchase").addEventListener("click", () => switchView("purchases"));

  document.getElementById("btn-reset-db").addEventListener("click", async () => {
    const typed = prompt('Restore the database to its initial sample dataset? Type RESET to confirm:');
    if (typed !== "RESET") {
      if (typed !== null) showToast("Reset cancelled: confirmation text did not match RESET.", "error");
      return;
    }
    try {
      await api("/api/database/reset", {
        method: "POST",
        body: JSON.stringify({ confirm: "RESET" }),
      });
      showToast("Database reset to initial sample dataset.");
      await refreshActiveView();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  // Products filters & modal
  document.getElementById("prod-apply-filters").addEventListener("click", loadProducts);
  document.getElementById("prod-clear-filters").addEventListener("click", () => {
    document.getElementById("prod-search").value = "";
    document.getElementById("prod-supplier-filter").value = "";
    document.getElementById("prod-min-price").value = "";
    document.getElementById("prod-max-price").value = "";
    document.getElementById("prod-low-stock").checked = false;
    loadProducts();
  });
  document.getElementById("prod-search").addEventListener("keydown", (e) => {
    if (e.key === "Enter") loadProducts();
  });
  document.getElementById("btn-add-product").addEventListener("click", () => openProductModal(null));

  // Suppliers search & modal
  document.getElementById("sup-apply-search").addEventListener("click", loadSuppliers);
  document.getElementById("sup-search").addEventListener("keydown", (e) => {
    if (e.key === "Enter") loadSuppliers();
  });
  document.getElementById("btn-add-supplier").addEventListener("click", () => openSupplierModal(null));

  // Purchases
  document.getElementById("pur-product").addEventListener("change", updatePurchasePreview);
  document.getElementById("pur-qty").addEventListener("input", updatePurchasePreview);
  document.getElementById("pur-filter-product").addEventListener("change", loadPurchases);
  document.getElementById("purchase-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const banner = document.getElementById("pur-tx-result");
    try {
      const res = await api("/api/purchases", {
        method: "POST",
        body: JSON.stringify({
          product_id: Number(document.getElementById("pur-product").value),
          qty: Number(document.getElementById("pur-qty").value),
          purchase_date: document.getElementById("pur-date").value,
        }),
      });
      banner.className = "tx-banner success";
      banner.classList.remove("hidden");
      banner.innerHTML = `<strong>COMMITTED:</strong> Purchase #${res.purchase.purchase_id} saved. Stock increased from <strong>${res.initial_stock}</strong> to <strong>${res.updated_stock}</strong>.`;
      showToast("Purchase committed atomically.");
      await loadPurchases();
    } catch (err) {
      banner.className = "tx-banner error";
      banner.classList.remove("hidden");
      banner.innerHTML = `<strong>REJECTED:</strong> ${esc(err.message)}`;
      showToast(err.message, "error");
    }
  });

  // Sales
  document.getElementById("sale-product").addEventListener("change", updateSalePreview);
  document.getElementById("sale-qty").addEventListener("input", updateSalePreview);
  document.getElementById("sale-filter-product").addEventListener("change", loadSales);
  document.getElementById("sale-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    await submitSaleTransaction(null);
  });
  document.getElementById("btn-test-rollback").addEventListener("click", async () => {
    const pid = Number(document.getElementById("sale-product").value);
    const product = state.products.find((p) => p.product_id === pid);
    const excessiveQty = (product ? product.stock_qty : 0) + 10;
    document.getElementById("sale-qty").value = String(excessiveQty);
    updateSalePreview();
    await submitSaleTransaction(excessiveQty);
  });

  // Reports
  document.getElementById("rep-refresh").addEventListener("click", loadReports);
  document.getElementById("rep-selector").addEventListener("change", renderReportsList);

  refreshActiveView();
});
