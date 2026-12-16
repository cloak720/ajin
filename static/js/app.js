/* =====================================================================
   OrderFlow — client script
   Talks to the Flask JSON API. The DSA page draws the Queue and BST
   from /api/dsa/state, i.e. from the real structures in server memory.
   ===================================================================== */

const OrderFlow = (() => {
  "use strict";

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  // ---------------------------------------------------------------
  // formatting
  // ---------------------------------------------------------------
  const inr = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" });
  const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

  function money(value) { return inr.format(value || 0); }

  function dateTime(value) {
    if (!value) return "—";
    const [d, t] = value.split(" ");
    const [y, m, day] = d.split("-");
    return `${day} ${MONTHS[Number(m) - 1]} ${y}, ${t.slice(0, 5)}`;
  }

  function esc(value) {
    return String(value ?? "")
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  // ---------------------------------------------------------------
  // API
  // ---------------------------------------------------------------
  async function api(url, options = {}) {
    let response;
    try {
      response = await fetch(url, {
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        ...options,
      });
    } catch (e) {
      const err = new Error("Could not reach the server. Is the app still running?");
      throw err;
    }
    let data = {};
    try { data = await response.json(); } catch (e) { /* empty body */ }
    if (!response.ok) {
      const err = new Error(data.error || `Request failed (${response.status}).`);
      err.fields = data.fields || null;
      err.status = response.status;
      throw err;
    }
    return data;
  }

  // ---------------------------------------------------------------
  // toasts (survive a reload through sessionStorage)
  // ---------------------------------------------------------------
  function toast(title, message, type = "success") {
    const box = $("#toasts");
    if (!box) return;
    const el = document.createElement("div");
    el.className = `toast ${type}`;
    el.setAttribute("role", type === "error" ? "alert" : "status");
    el.innerHTML = `
      <div><div class="toast-title">${esc(title)}</div><div class="toast-msg">${esc(message)}</div></div>
      <button class="icon-btn" aria-label="Dismiss">&times;</button>`;
    el.querySelector("button").addEventListener("click", () => el.remove());
    box.appendChild(el);
    setTimeout(() => el.remove(), type === "error" ? 7000 : 4500);
  }

  function reloadWith(title, message, lastOp) {
    sessionStorage.setItem("of:toast", JSON.stringify({ title, message }));
    if (lastOp) sessionStorage.setItem("of:lastOp", JSON.stringify(lastOp));
    window.location.reload();
  }

  function takeLastOp() {
    const raw = sessionStorage.getItem("of:lastOp");
    sessionStorage.removeItem("of:lastOp");
    try { return raw ? JSON.parse(raw) : null; } catch (e) { return null; }
  }

  function showPendingToast() {
    const raw = sessionStorage.getItem("of:toast");
    if (!raw) return;
    sessionStorage.removeItem("of:toast");
    try {
      const t = JSON.parse(raw);
      toast(t.title, t.message);
    } catch (e) { /* ignore */ }
  }

  // ---------------------------------------------------------------
  // modals
  // ---------------------------------------------------------------
  let lastFocus = null;

  function openModal(id) {
    const modal = document.getElementById(id);
    if (!modal) return;
    lastFocus = document.activeElement;
    modal.hidden = false;
    document.body.style.overflow = "hidden";
    const first = modal.querySelector("input, button:not([data-close-modal])") || modal.querySelector("button");
    if (first) first.focus();
  }

  function closeModal(modal) {
    if (!modal || modal.hidden) return;
    modal.hidden = true;
    document.body.style.overflow = "";
    if (lastFocus) lastFocus.focus();
  }

  function initModals() {
    document.addEventListener("click", (e) => {
      const opener = e.target.closest("[data-open-modal]");
      if (opener) { openModal(opener.dataset.openModal); return; }
      if (e.target.closest("[data-close-modal]")) { closeModal(e.target.closest(".modal")); return; }
      if (e.target.classList.contains("modal")) closeModal(e.target);
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") $$(".modal").forEach((m) => closeModal(m));
    });
  }

  // ---------------------------------------------------------------
  // create order (ENQUEUE)
  // ---------------------------------------------------------------
  function clearFieldErrors(form) {
    $$(".field-error", form).forEach((p) => (p.textContent = ""));
    $$("input", form).forEach((i) => i.classList.remove("invalid"));
  }

  function showFieldErrors(form, fields) {
    let firstBad = null;
    Object.entries(fields).forEach(([name, msg]) => {
      const p = $(`[data-error-for="${name}"]`, form);
      const input = form.elements[name];
      if (p) p.textContent = msg;
      if (input) {
        input.classList.add("invalid");
        if (!firstBad) firstBad = input;
      }
    });
    if (firstBad) firstBad.focus();
  }

  function validateLocally(data) {
    const errors = {};
    if (data.order_id && !/^\d+$/.test(data.order_id)) errors.order_id = "Order ID must be a whole number.";
    if (data.customer_name.trim().length < 2) errors.customer_name = "Customer name must be 2 to 60 characters.";
    if (data.product_name.trim().length < 2) errors.product_name = "Product name must be 2 to 80 characters.";
    if (!/^\d+$/.test(data.quantity) || Number(data.quantity) < 1) errors.quantity = "Quantity must be a whole number of at least 1.";
    if (!(Number(data.total_amount) > 0)) errors.total_amount = "Total amount must be greater than zero.";
    return errors;
  }

  function initCreateForm() {
    const form = $("#create-form");
    if (!form) return;
    const submit = $("#create-submit");

    form.addEventListener("input", (e) => {
      e.target.classList.remove("invalid");
      const p = $(`[data-error-for="${e.target.name}"]`, form);
      if (p) p.textContent = "";
    });

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      clearFieldErrors(form);
      const data = Object.fromEntries(new FormData(form).entries());
      const local = validateLocally(data);
      if (Object.keys(local).length) { showFieldErrors(form, local); return; }

      submit.classList.add("loading");
      submit.textContent = "Placing…";
      try {
        const res = await api("/api/orders", { method: "POST", body: JSON.stringify(data) });
        reloadWith("Order placed", res.message, { type: "enqueue", id: res.order.order_id });
      } catch (err) {
        if (err.fields) showFieldErrors(form, err.fields);
        else if (err.status === 409 && /already exists/.test(err.message)) showFieldErrors(form, { order_id: err.message });
        toast("Order not placed", err.message, "error");
        submit.classList.remove("loading");
        submit.textContent = "Place order";
      }
    });
  }

  // ---------------------------------------------------------------
  // queue actions (DEQUEUE / PEEK)
  // ---------------------------------------------------------------
  async function processNext(button) {
    if (button) { button.classList.add("loading"); }
    try {
      const res = await api("/api/queue/process", { method: "POST" });
      reloadWith("Order processed", res.message, { type: "dequeue", id: res.order.order_id });
    } catch (err) {
      toast("Nothing processed", err.message, "error");
      if (button) button.classList.remove("loading");
    }
  }

  function orderDetailsHtml(order, extraRows = "") {
    return `
      <dl class="kv">
        <dt>Order</dt><dd><span class="id">${esc(order.order_id)}</span></dd>
        <dt>Customer</dt><dd>${esc(order.customer_name)}</dd>
        <dt>Product</dt><dd>${esc(order.product_name)}</dd>
        <dt>Quantity</dt><dd class="tnum">${esc(order.quantity)}</dd>
        <dt>Total amount</dt><dd class="tnum">${esc(money(order.total_amount))}</dd>
        <dt>Status</dt><dd><span class="badge badge-${esc(order.status.toLowerCase())}">${esc(order.status)}</span></dd>
        <dt>Created</dt><dd>${esc(dateTime(order.created_at))}</dd>
        ${order.processed_at ? `<dt>Processed</dt><dd>${esc(dateTime(order.processed_at))}</dd>` : ""}
        ${extraRows}
      </dl>`;
  }

  async function viewNext() {
    try {
      const res = await api("/api/queue/next");
      $("#detail-title").textContent = "Next order to process";
      $("#detail-sub").textContent = `Front of the queue · ${res.queue_length} order${res.queue_length === 1 ? "" : "s"} waiting`;
      $("#detail-body").innerHTML = orderDetailsHtml(res.order, `<dt>Position</dt><dd>1 of ${res.queue_length} (front)</dd>`);
      $("#detail-foot").innerHTML = `
        <button type="button" class="btn" data-close-modal>Close</button>
        <button type="button" class="btn btn-primary" data-action="process-next">Process this order</button>`;
      openModal("detail-modal");
    } catch (err) {
      toast("Queue is empty", err.message, "error");
    }
  }

  function initActions() {
    document.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-action]");
      if (!btn || btn.disabled) return;
      if (btn.dataset.action === "process-next") processNext(btn);
      if (btn.dataset.action === "view-next") viewNext();
    });

    // clickable table rows
    $$(".row-link").forEach((row) => {
      row.tabIndex = 0;
      row.addEventListener("click", () => (window.location.href = row.dataset.href));
      row.addEventListener("keydown", (e) => {
        if (e.key === "Enter") window.location.href = row.dataset.href;
      });
    });
  }

  function initShortcuts() {
    document.addEventListener("keydown", (e) => {
      if (e.key !== "/" || e.ctrlKey || e.metaKey) return;
      const tag = (document.activeElement && document.activeElement.tagName) || "";
      if (tag === "INPUT" || tag === "TEXTAREA") return;
      const input = $(".lookup input");
      if (input) { e.preventDefault(); input.focus(); }
    });
  }

  function initSidebar() {
    const sidebar = $("#sidebar");
    const btn = $("#menu-btn");
    const scrim = $("#sidebar-scrim");
    if (!sidebar || !btn) return;
    btn.addEventListener("click", () => sidebar.classList.toggle("open"));
    scrim.addEventListener("click", () => sidebar.classList.remove("open"));
  }

  // ---------------------------------------------------------------
  // Search page
  // ---------------------------------------------------------------
  function pathHtml(path, foundKey) {
    if (!path.length) return `<span class="muted">The tree is empty.</span>`;
    return path.map((k, i) => {
      const chip = `<span class="node-chip ${k === foundKey ? "hit" : ""}">${esc(k)}</span>`;
      return i === 0 ? chip : `<span class="arrow">→</span>${chip}`;
    }).join("");
  }

  function plural(n, word) { return `${n} ${word}${n === 1 ? "" : "s"}`; }

  function renderSearchResult(id, res) {
    const out = $("#search-result");
    const queueStep = res.location === "queue"
      ? `<li class="hit"><div class="step-title">Queue scan</div>
           <div class="step-text">Found at position ${res.queue_position} after ${plural(res.queue_scanned, "comparison")}, scanning from the front.</div></li>`
      : `<li><div class="step-title">Queue scan</div>
           <div class="step-text">Checked ${plural(res.queue_scanned, "pending order")}. Not in the queue.</div></li>`;

    let bstStep;
    if (res.location === "queue") {
      bstStep = `<li><div class="step-title">BST search</div>
        <div class="step-text">Not needed. The order is still pending, so it has not been inserted into the tree yet.</div></li>`;
    } else {
      const n = res.bst_path.length;
      bstStep = `<li class="${res.found ? "hit" : ""}"><div class="step-title">BST search</div>
        <div class="step-text">${res.found
          ? `Found after ${plural(n, "comparison")}, going left for smaller IDs and right for larger ones.`
          : n ? `Reached an empty subtree after ${plural(n, "comparison")}. Not in the tree.` : "The tree is empty."}</div>
        ${n ? `<div class="path">${pathHtml(res.bst_path, res.found ? id : null)}</div>` : ""}</li>`;
    }

    const trace = `<section class="card"><div class="card-head"><h2>How it was found</h2></div>
      <ol class="steps">${queueStep}${bstStep}</ol></section>`;

    if (!res.found) {
      out.innerHTML = `<div class="result-grid">
        <section class="card"><div class="empty">No order <strong>#${esc(id)}</strong> in the queue or in the processed records.</div></section>
        ${trace}</div>`;
      return;
    }

    const o = res.order;
    const where = res.location === "queue"
      ? `Waiting in the pending queue at position ${res.queue_position}`
      : "Stored in the processed records (BST)";
    const actions = [];
    if (res.location === "bst") actions.push(`<a class="btn" href="/dsa?find=${encodeURIComponent(o.order_id)}">Show node in tree</a>`);
    if (res.location === "queue" && res.queue_position === 1) actions.push(`<button class="btn btn-primary" data-action="process-next">Process this order</button>`);
    if (res.location === "queue") actions.push(`<a class="link" href="/queue">Open queue</a>`);

    out.innerHTML = `<div class="result-grid">
      <section class="card">
        <div class="result-body">
          <div class="result-title">
            <span class="id">${esc(o.order_id)}</span>
            <span class="badge badge-${esc(o.status.toLowerCase())}">${esc(o.status)}</span>
          </div>
          <p class="result-where">${esc(where)}</p>
          ${orderDetailsHtml(o)}
          ${actions.length ? `<div class="result-actions">${actions.join("")}</div>` : ""}
        </div>
      </section>
      ${trace}</div>`;
  }

  async function runSearch(id) {
    const error = $("#search-error");
    const input = $("#search-id");
    error.textContent = "";
    input.classList.remove("invalid");
    if (!/^\d{1,5}$/.test(id)) {
      error.textContent = "Enter a numeric Order ID (up to 5 digits).";
      input.classList.add("invalid");
      $("#search-result").innerHTML = "";
      return;
    }
    try {
      const res = await api(`/api/orders/${encodeURIComponent(id)}`);
      renderSearchResult(Number(id), res);
      history.replaceState(null, "", `?id=${encodeURIComponent(id)}`);
    } catch (err) {
      error.textContent = err.message;
    }
  }

  function initSearchPage() {
    const form = $("#search-form");
    const input = $("#search-id");
    form.addEventListener("submit", (e) => { e.preventDefault(); runSearch(input.value.trim()); });
    const initial = new URLSearchParams(location.search).get("id");
    if (initial) { input.value = initial; runSearch(initial.trim()); }
    else input.focus();
  }

  // ---------------------------------------------------------------
  // DSA page — Queue and BST drawn from live server state
  // ---------------------------------------------------------------
  const SVG_NS = "http://www.w3.org/2000/svg";
  const tree = { nodes: new Map(), edges: new Map(), inorder: [], timer: null };

  const ARROW_LEFT = `<svg viewBox="0 0 34 14" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M33 7H2M8 1L2 7l6 6"/></svg>`;

  function renderQueue(items, lastOp) {
    const box = $("#qviz");
    const dequeueBtn = $("#dsa-dequeue");
    if (dequeueBtn) dequeueBtn.disabled = items.length === 0;

    const outPort = `<div class="q-port">${ARROW_LEFT}<strong>Dequeue</strong>leaves from front</div>`;
    const inPort = `<div class="q-port">${ARROW_LEFT}<strong>Enqueue</strong>joins at rear</div>`;

    if (!items.length) {
      box.innerHTML = `${outPort}<div class="q-empty">Queue is empty · front and rear point to nothing</div>${inPort}`;
      return;
    }
    const slots = items.map((o, i) => {
      const isFront = i === 0;
      const isRear = i === items.length - 1;
      const added = lastOp && lastOp.type === "enqueue" && lastOp.id === o.order_id;
      const pointers = [
        isFront ? `<span class="q-pointer front">FRONT</span>` : "",
        isRear ? `<span class="q-pointer">REAR</span>` : "",
      ].join("");
      return `<div class="q-slot ${isFront ? "front" : ""} ${added ? "just-added" : ""}">
        <div class="q-cell" title="${esc(o.customer_name)} · ${esc(money(o.total_amount))}">
          <span class="q-idx">index ${i}</span>
          <span class="id q-id">${esc(o.order_id)}</span>
          <span class="q-name">${esc(o.customer_name)}</span>
          <span class="q-amt">${esc(money(o.total_amount))}</span>
        </div>
        <div class="q-pointers">${pointers}</div>
      </div>`;
    }).join("");
    const ghost = `<div class="q-slot ghost"><div class="q-cell">next order<br>goes here</div><div class="q-pointers"></div></div>`;
    box.innerHTML = `${outPort}<div class="q-lane">${slots}${ghost}</div>${inPort}`;
  }

  function svgEl(name, attrs) {
    const el = document.createElementNS(SVG_NS, name);
    Object.entries(attrs).forEach(([k, v]) => el.setAttribute(k, v));
    return el;
  }

  function renderTree(root) {
    const svg = $("#tree-svg");
    const wrap = $("#tree-wrap");
    svg.innerHTML = "";
    tree.nodes.clear();
    tree.edges.clear();
    $(".tree-empty", wrap)?.remove();

    if (!root) {
      svg.setAttribute("width", 0);
      svg.setAttribute("height", 0);
      wrap.insertAdjacentHTML("beforeend", `<div class="tree-empty">The tree is empty. Process an order from the queue to insert the first node.</div>`);
      return;
    }

    // x = position in an inorder walk, y = depth. This keeps every left
    // child to the left of its parent and every right child to the right.
    const placed = [];
    let index = 0;
    let maxDepth = 0;
    (function walk(node, depth, parent) {
      if (!node) return;
      walk(node.left, depth + 1, node);
      placed.push({ key: node.key, x: index++, depth, parent: parent ? parent.key : null });
      maxDepth = Math.max(maxDepth, depth);
      walk(node.right, depth + 1, node);
    })(root, 0, null);

    // spread nodes to use the panel width, within readable limits
    const R = 22, GAP_Y = 76, PAD_X = 40, PAD_TOP = 44, PAD_BOTTOM = 28;
    const available = wrap.clientWidth - PAD_X * 2;
    const GAP_X = placed.length > 1
      ? Math.max(54, Math.min(110, available / (placed.length - 1)))
      : 0;
    const width = Math.max(PAD_X * 2 + (placed.length - 1) * GAP_X, 320);
    const height = PAD_TOP + maxDepth * GAP_Y + PAD_BOTTOM + R;
    const offset = (width - (PAD_X * 2 + (placed.length - 1) * GAP_X)) / 2;
    svg.setAttribute("width", width);
    svg.setAttribute("height", height);
    svg.setAttribute("viewBox", `0 0 ${width} ${height}`);

    const pos = new Map();
    placed.forEach((p) => pos.set(p.key, {
      x: offset + PAD_X + p.x * GAP_X,
      y: PAD_TOP + p.depth * GAP_Y + 4,
    }));

    const edgeLayer = svgEl("g", {});
    const nodeLayer = svgEl("g", {});
    svg.append(edgeLayer, nodeLayer);

    placed.forEach((p) => {
      if (p.parent === null) return;
      const a = pos.get(p.parent), b = pos.get(p.key);
      const line = svgEl("line", { x1: a.x, y1: a.y, x2: b.x, y2: b.y, class: "t-edge" });
      edgeLayer.appendChild(line);
      tree.edges.set(p.key, line); // edge identified by its child
    });

    placed.forEach((p) => {
      const { x, y } = pos.get(p.key);
      const g = svgEl("g", { class: `t-node ${p.parent === null ? "root" : ""}`, transform: `translate(${x},${y})` });
      g.appendChild(svgEl("circle", { r: R }));
      const text = svgEl("text", {});
      text.textContent = p.key;
      g.appendChild(text);
      const title = svgEl("title", {});
      title.textContent = `Order #${p.key}`;
      g.appendChild(title);
      nodeLayer.appendChild(g);
      tree.nodes.set(p.key, g);
    });

    const rootPos = pos.get(root.key);
    const label = svgEl("text", { x: rootPos.x, y: rootPos.y - R - 10, class: "t-label" });
    label.textContent = "root";
    nodeLayer.appendChild(label);
  }

  function clearTreeHighlight() {
    if (tree.timer) { clearInterval(tree.timer); tree.timer = null; }
    tree.nodes.forEach((g) => g.classList.remove("on-path", "found", "visited", "current", "just-added"));
    tree.edges.forEach((l) => l.classList.remove("on-path"));
    $("#inorder-btn").disabled = tree.inorder.length === 0;
  }

  function highlightPath(path, foundKey) {
    path.forEach((key, i) => {
      const g = tree.nodes.get(key);
      if (g) g.classList.add(key === foundKey ? "found" : "on-path");
      if (i > 0 && tree.edges.has(key)) tree.edges.get(key).classList.add("on-path");
    });
    const target = tree.nodes.get(foundKey ?? path[path.length - 1]);
    if (target) target.scrollIntoView({ block: "nearest", inline: "center" });
  }

  function setTrace(html, isError = false) {
    const el = $("#tree-trace");
    el.classList.toggle("error", isError);
    el.innerHTML = html;
  }

  function renderInorderStrip(keys, currentIndex = -1) {
    const strip = $("#inorder-strip");
    if (!tree.inorder.length) {
      strip.innerHTML = `<span class="placeholder">No nodes yet.</span>`;
      return;
    }
    if (!keys.length) {
      strip.innerHTML = `<span class="placeholder">Run the traversal to list nodes in visiting order.</span>`;
      return;
    }
    strip.innerHTML = keys.map((k, i) =>
      `${i ? `<span class="sep">→</span>` : ""}<span class="node-chip ${i === currentIndex ? "hit" : ""}">${esc(k)}</span>`
    ).join("");
  }

  function runInorder() {
    clearTreeHighlight();
    const keys = tree.inorder;
    if (!keys.length) return;
    $("#inorder-btn").disabled = true;
    setTrace(`Inorder traversal: visit left subtree, then the node, then right subtree.`);
    let i = 0;
    const step = () => {
      if (i > 0) {
        const prev = tree.nodes.get(keys[i - 1]);
        prev.classList.remove("current");
        prev.classList.add("visited");
      }
      if (i === keys.length) {
        clearInterval(tree.timer);
        tree.timer = null;
        renderInorderStrip(keys);
        $("#inorder-btn").disabled = false;
        setTrace(`Done: ${keys.length} node${keys.length === 1 ? "" : "s"} visited in ascending Order ID, with no sorting step.`);
        return;
      }
      tree.nodes.get(keys[i]).classList.add("current");
      renderInorderStrip(keys.slice(0, i + 1), i);
      i += 1;
    };
    step();
    tree.timer = setInterval(step, 520);
  }

  async function findInTree(id, { quiet = false, insertedNote = false } = {}) {
    clearTreeHighlight();
    if (!/^\d{1,5}$/.test(String(id))) {
      setTrace("Enter a numeric Order ID (up to 5 digits).", true);
      return;
    }
    try {
      const res = await api(`/api/orders/${encodeURIComponent(id)}`);
      const key = Number(id);
      if (res.location === "queue") {
        setTrace(`<span class="tnum">#${key}</span> is still pending at queue position ${res.queue_position}. It is not in the BST until it is dequeued.`, true);
        return;
      }
      highlightPath(res.bst_path, res.found ? key : null);
      const pathText = res.bst_path.map((k) => `<span class="tnum">${k}</span>`).join(" → ");
      if (insertedNote && res.found) {
        const parent = res.bst_path[res.bst_path.length - 2];
        setTrace(parent === undefined
          ? `Dequeued <span class="tnum">#${key}</span> and inserted it as the root.`
          : `Dequeued <span class="tnum">#${key}</span> and inserted it: ${pathText}, placed as the ${key < parent ? "left" : "right"} child of <span class="tnum">${parent}</span>.`);
        tree.nodes.get(key)?.classList.add("just-added");
      } else if (res.found) {
        setTrace(`Found <span class="tnum">#${key}</span> after ${res.bst_path.length} comparison${res.bst_path.length === 1 ? "" : "s"}: ${pathText}`);
      } else {
        setTrace(res.bst_path.length
          ? `<span class="tnum">#${key}</span> is not in the tree. Search path: ${pathText} → empty subtree.`
          : "The tree is empty.", true);
      }
    } catch (err) {
      if (!quiet) setTrace(err.message, true);
    }
  }

  async function initDsaPage() {
    const lastOp = bootLastOp;
    let state;
    try {
      state = await api("/api/dsa/state");
    } catch (err) {
      toast("Could not load structures", err.message, "error");
      return;
    }

    renderQueue(state.queue, lastOp);
    tree.inorder = state.inorder;
    renderTree(state.tree);

    // re-fit the drawing when the window size changes
    let lastWidth = $("#tree-wrap").clientWidth;
    let resizeTimer = null;
    window.addEventListener("resize", () => {
      clearTimeout(resizeTimer);
      resizeTimer = setTimeout(() => {
        const w = $("#tree-wrap").clientWidth;
        if (w === lastWidth) return;
        lastWidth = w;
        clearTreeHighlight();
        renderTree(state.tree);
        renderInorderStrip([]);
        setTrace("");
      }, 150);
    });
    renderInorderStrip([]);
    $("#inorder-btn").disabled = state.inorder.length === 0;
    $("#tree-meta").innerHTML = `
      <span>Nodes <span class="tnum">${state.tree_size}</span></span>
      <span>Height <span class="tnum">${state.tree_height}</span></span>
      <span>Root <span class="tnum">${state.root ?? "—"}</span></span>`;

    $("#inorder-btn").addEventListener("click", runInorder);
    $("#tree-reset").addEventListener("click", () => {
      clearTreeHighlight();
      renderInorderStrip([]);
      setTrace("");
    });
    $("#tree-search-form").addEventListener("submit", (e) => {
      e.preventDefault();
      renderInorderStrip([]);
      findInTree($("#tree-search-id").value.trim());
    });

    const find = new URLSearchParams(location.search).get("find");
    if (lastOp && lastOp.type === "dequeue") {
      findInTree(lastOp.id, { insertedNote: true, quiet: true });
    } else if (lastOp && lastOp.type === "enqueue") {
      setTrace(`Enqueued <span class="tnum">#${lastOp.id}</span> at the rear of the queue.`);
    } else if (find) {
      $("#tree-search-id").value = find;
      findInTree(find);
    }
  }

  // ---------------------------------------------------------------
  // boot
  // ---------------------------------------------------------------
  let bootLastOp = null;

  document.addEventListener("DOMContentLoaded", () => {
    // read once on every page so a stale value never lingers
    bootLastOp = takeLastOp();
    initModals();
    initCreateForm();
    initActions();
    initSidebar();
    initShortcuts();
    showPendingToast();
  });

  return {
    initSearchPage: () => document.addEventListener("DOMContentLoaded", initSearchPage),
    initDsaPage: () => document.addEventListener("DOMContentLoaded", initDsaPage),
  };
})();
