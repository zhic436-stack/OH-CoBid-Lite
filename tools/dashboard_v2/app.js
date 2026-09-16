/* OH-CoBid 展示层 v2 —— 只读渲染。
   所有数值都来自 /api/overview、/api/tasks、/api/replay、/api/cost，
   这些接口又只读 results/phase2A_baseline_v1/ 下的 artifact。前端不做任何实验计算。 */
(function () {
  var state = { overview: null, tasks: [], replay: null, cost: null, taskId: "" };
  var TITLES = {
    overview:    ["系统总览", "OpenHarmony 分布式多 Agent 自主协商系统"],
    topology:    ["Agent 拓扑", "Agent 网络 · 任务输入 → 协商 → 锁定"],
    negotiation: ["协商过程", "Bid → Score → Allocation → Cross-check → Lock"],
    cost:        ["成本对比", "同样完成任务的两种协作方式，代价差多少"]
  };
  var AGENT_ROLE = { agent_A: "主协商 Agent", agent_B: "交叉校验 Agent", agent_C: "交叉校验 Agent" };

  function el(id) { return document.getElementById(id); }
  function esc(s) {
    return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }
  function num(v, d) { return (v == null || isNaN(v)) ? "—" : Number(v).toFixed(d == null ? 0 : d); }
  function getJSON(url) { return fetch(url).then(function (r) { return r.json(); }); }
  function join(a) { return a.join(""); }

  /* ---------------- 顶部与侧栏 ---------------- */
  function paintChrome() {
    var o = state.overview;
    if (!o) return;
    var t = o.terminal || {};
    var isHarmony = (t.kind || "").indexOf("HarmonyOS") >= 0;
    el("chip-terminal").innerHTML = isHarmony
      ? "HarmonyOS 终端 · " + esc(t.remote || "") + " <b>×" + (t.access_count || 0) + "</b>"
      : esc(t.kind || "未识别终端");
    el("chip-transport").innerHTML = "Transport · <b>" + esc(o.transport || "loopback") + "</b>";
    el("chip-bridge").innerHTML = "Bridge · <b>" + esc((o.bridge || {}).tag || "—") + "</b>";
    el("side-terminal").innerHTML = isHarmony
      ? "<b>HarmonyOS Device</b><br>MatePad 11 · " + esc(t.remote || "") + "<br><span class='muted'>User Interaction Terminal</span>"
      : "等待 HarmonyOS 终端接入<br><span class='muted'>仅读取服务端访问记录</span>";
  }

  /* ---------------- ① 系统总览 ---------------- */
  function viewOverview() {
    var o = state.overview || {};
    var t = o.terminal || {};
    var c = o.consensus || {};
    var task = o.task || {};
    var agents = o.agents || [];
    var isHarmony = (t.kind || "").indexOf("HarmonyOS") >= 0;

    var stats = join([
      card("当前连接终端", isHarmony ? "HarmonyOS Device" : esc(t.kind || "未识别"),
           (isHarmony ? "MatePad 11 · " + esc(t.remote) : "等待真实设备接入") + " · 记录 " + (t.access_count || 0) + " 次", true),
      card("Agent 数量", String(agents.length || 0), "agent_A / agent_B / agent_C", false),
      card("Transport 状态", esc(o.transport || "loopback"), "固定口径：算法实验走同进程环回", true),
      card("当前任务状态", esc(task.task_id || "—"), "类别 " + esc(task.category || "—") + " · 判定 " + (task.correct ? "正确" : "—"), false),
      card("Consensus 状态", esc((c.decision || "—").toUpperCase()),
           "选中 " + esc(c.selected_agent || "—") + " · 交叉检查 " + (c.passed || 0) + "/" + (c.total || 0) + " 通过", false)
    ]);

    var nodes = join([
      "<div class='stack'>",
        "<div class='node'><div class='t'>HarmonyOS Device · MatePad 11</div><div class='s'>用户侧交互终端（不是计算节点）</div></div>",
        "<div class='link'></div>",
        "<div class='node'><div class='t'>User Interaction Layer</div><div class='s'>浏览器访问控制台 · 服务端留取访问记录</div></div>",
        "<div class='link'></div>",
        "<div class='node core'><div class='t'>OH-CoBid System Console</div><div class='s'>只读回放 Phase 2-A artifact</div></div>",
        "<div class='link'></div>",
        "<div class='fan'>",
          agentChips(agents),
        "</div>",
      "</div>"
    ]);

    var chains = join([
      "<div class='chains'>",
        "<div class='chain'><h4>展示链 · User Interaction</h4><ol>",
          "<li>HarmonyOS Device（MatePad 11）</li>",
          "<li>User Interaction Terminal</li>",
          "<li>OH-CoBid Dashboard</li>",
        "</ol><div class='tagline'>平板只做交互入口；其 UA 与来源 IP 由服务端记录取证。</div></div>",
        "<div class='chain'><h4>计算链 · Agent System</h4><ol>",
          "<li>Agent System（三个 Agent 的协商）</li>",
          "<li>Transport Layer（同进程环回）</li>",
          "<li>OpenHarmony Compatible DSoftBus Environment <span class='muted'>（通信底座，独立验收）</span></li>",
        "</ol><div class='tagline'>跨设备链路由已验收冻结的 DSoftBus 兼容栈单独主张，本页不合并两条链。</div></div>",
      "</div>"
    ]);

    return join([
      "<div class='grid k5'>", stats, "</div>",
      "<div class='card' style='margin-top:16px'><h3>系统视角</h3>",
      "<div class='cap'>一个中心系统节点，上接交互终端、下挂 Agent 网络</div>",
      nodes, "</div>",
      "<div style='margin-top:16px'>", chains, "</div>",
      "<div class='note' style='margin-top:16px'><span class='t'>口径边界</span>",
      "运行环境是 openEuler Embedded 22.03-LTS-SP4 + DSoftBus 3.1 兼容栈 + QEMU，<b>不是 OpenHarmony 真机</b>；",
      "HarmonyOS 平板是用户侧交互入口，<b>不承担 Agent 计算</b>，本页不主张「鸿蒙设备运行 Agent」。</div>"
    ]);
  }

  function card(k, v, n, small) {
    return "<div class='card stat'><div class='k'>" + esc(k) + "</div>" +
           "<div class='v" + (small ? " sm" : "") + "'>" + v + "</div>" +
           "<div class='n'>" + n + "</div></div>";
  }

  function agentChips(agents) {
    if (!agents || !agents.length) return "<div class='muted'>—</div>";
    var g3 = ((state.replay || {}).g3 || {}).steps || {};
    var sel = ((state.replay || {}).g3 || {}).selected_agent;
    var bids = {}; (g3.bids || []).forEach(function (b) { bids[b.agent] = b.value; });
    var scores = {}; (g3.scores || []).forEach(function (s) { scores[s.agent] = s.value; });
    return agents.map(function (a) {
      var st = (a === sel) ? "<span class='badge sel'>选中</span>" : "<span class='badge ok'>校验通过</span>";
      return "<div class='agent-node'><div class='an'><span>" + esc(a) + "</span>" + st + "</div>" +
        "<div class='meta'>device_id：device_" + esc(a) + "<br>Bid " + num(bids[a], 3) + " · Score " + num(scores[a], 3) +
        "<br>" + esc(AGENT_ROLE[a] || "Agent") + "</div></div>";
    }).join("");
  }

  /* ---------------- ② Agent 拓扑 ---------------- */
  function viewTopology() {
    var g3 = ((state.replay || {}).g3 || {});
    var steps = g3.steps || {};
    var agents = (state.overview || {}).agents || [];
    var bids = {}; (steps.bids || []).forEach(function (b) { bids[b.agent] = b.value; });
    var scores = {}; (steps.scores || []).forEach(function (s) { scores[s.agent] = s.value; });
    var maxBid = Math.max.apply(null, (steps.bids || [{ value: 1 }]).map(function (b) { return b.value; }));
    var maxScore = Math.max.apply(null, (steps.scores || [{ value: 1 }]).map(function (s) { return s.value; }));

    function node(a) {
      var sel = (a === g3.selected_agent);
      var passed = (steps.cross_checks || []).some(function (c) { return c.agent === a && c.result === "pass"; });
      var badge = sel ? "<span class='badge sel'>Allocation</span>"
                      : (passed ? "<span class='badge ok'>Cross-check pass</span>" : "<span class='badge'>待命</span>");
      return "<div class='agent-node' style='width:250px'>" +
        "<div class='an'><span>" + esc(a) + "</span>" + badge + "</div>" +
        "<div class='meta'>device_id：device_" + esc(a) + "</div>" +
        barLine("Bid", bids[a], maxBid) +
        barLine("Score", scores[a], maxScore) +
        "<div class='meta'>" + esc(AGENT_ROLE[a] || "Agent") + "</div>" +
      "</div>";
    }

    var chain = join([
      "<div class='stack'>",
        "<div class='node'><div class='t'>任务输入</div><div class='s'>" + esc(((state.replay || {}).task || {}).task_id || "") +
          " · 类别 " + esc((((state.replay || {}).task || {}).input || {}).category || "") + "</div></div>",
        "<div class='link'></div>",
        "<div class='node' style='min-width:820px'><div class='t'>Agent Network</div><div class='s'>每个 Agent 归属一台设备（异构能力）</div>" +
          "<div class='fan' style='margin-top:12px'>" + agents.map(node).join("") + "</div></div>",
        "<div class='link'></div>",
        "<div class='node'><div class='t'>Negotiation</div><div class='s'>Bid → Score → Allocation → Cross-check</div></div>",
        "<div class='link'></div>",
        "<div class='node core'><div class='t'>Consensus Locked " + (g3.decision ? "✓" : "") + "</div>" +
          "<div class='s'>锁定给 " + esc(g3.selected_agent || "—") + " · 仍保留异议标记，不重开讨论</div></div>",
      "</div>"
    ]);

    return join([
      "<div class='ctrl'>",
        "<span class='muted' style='font-size:12.5px'>选择任务：</span>",
        taskSelect(),
        "<span class='muted' style='font-size:12.5px'>图中的数值全部来自该任务的真实 artifact</span>",
      "</div>",
      "<div class='card'><h3>Agent 网络拓扑</h3>",
      "<div class='cap'>节点 + 连线表达协作关系，不堆日志</div>", chain, "</div>",
      "<div class='note' style='margin-top:16px'><span class='t'>怎么看这张图</span>",
      "每个 Agent 绑定一个 device_id，报出 Bid（把握）后被历史校准成 Score，确定性规则选出执行者；",
      "另外两个 Agent 做交叉检查。<b>平板不在这张图里</b>——它是交互终端，不参与协商计算。</div>"
    ]);
  }

  function barLine(label, v, max) {
    var w = max > 0 ? Math.max(2, Math.round((v / max) * 100)) : 0;
    return "<div class='bar-row'><span class='lab'>" + esc(label) + "</span>" +
      "<span class='bar-track'><span class='bar-fill' style='width:" + w + "%'></span></span>" +
      "<span class='val'>" + num(v, 3) + "</span></div>";
  }

  /* ---------------- ③ 协商过程 ---------------- */
  function viewNegotiation() {
    var r = state.replay || {};
    var g3 = r.g3 || {};
    var steps = g3.steps || {};
    var maxBid = Math.max.apply(null, (steps.bids || [{ value: 1 }]).map(function (b) { return b.value; }));
    var maxScore = Math.max.apply(null, (steps.scores || [{ value: 1 }]).map(function (s) { return s.value; }));

    var s1 = step(1, "任务发布", "<div class='inline'>任务 id <b>" + esc((r.task || {}).task_id || "") +
      "</b>　类别 <b>" + esc((((r.task || {}).input || {}).category) || "") + "</b>　三个 Agent 同时收到</div>");
    var s2 = step(2, "Agent Bid · 报出把握", bars(steps.bids, maxBid, false) +
      "<div class='inline muted' style='margin-top:8px'>竞价不调用大模型——由程序按本地能力参数生成，这是成本优势的来源</div>");
    var s3 = step(3, "Score · 历史校准", bars(steps.scores, maxScore, false) +
      "<div class='inline muted' style='margin-top:8px'>用历史成功率修正自报置信度，压掉「过度自信」</div>");
    var s4 = step(4, "Allocation · 确定性选人",
      "<div class='inline'>选中 <span class='badge sel' style='font-size:13px'>" + esc(steps.allocation || "—") + "</span>　" +
      "<span class='muted'>各节点用同一套规则本地独立算出同一结论，不需要中心协调者</span></div>");
    var s5 = step(5, "Cross-check · 交叉检查",
      "<div class='inline'>" + (steps.cross_checks || []).map(function (c) {
        return "<span class='badge ok'>" + esc(c.agent) + " → " + esc(c.result) + "</span>";
      }).join(" ") + "</div>" +
      "<div class='inline muted' style='margin-top:8px'>只接受能指回证据的异议；「我觉得不好」不算数</div>");
    var s6 = step(6, "Consensus Locked", "<div class='inline'>决策 <b>" + esc((g3.decision || "—").toUpperCase()) +
      "</b>　答案 <b>" + esc(g3.answer || "—") + "</b>　判定 <b>" + (g3.correct ? "正确" : "错误") + "</b></div>" +
      "<div class='inline muted' style='margin-top:8px'>有异议也仍然锁定，不重开讨论、不 rebid</div>", true);

    return join([
      "<div class='ctrl'>",
        "<span class='muted' style='font-size:12.5px'>选择任务：</span>", taskSelect(),
        "<button onclick='window.__v2play()'>▶ 重播协商过程</button>",
        "<span class='muted' style='font-size:12.5px'>六步走完即锁定；数值来自该任务的 trace</span>",
      "</div>",
      "<div class='card'><h3>协商过程</h3><div class='cap'>Bid → Score → Allocation → Cross-check → Lock</div>",
      "<div class='steps' id='steps'>" + s1 + s2 + s3 + s4 + s5 + s6 + "</div></div>",
      "<div class='note' style='margin-top:16px'><span class='t'>为什么把过程限死</span>",
      "多轮讨论的代价是硬的：三个 Agent 辩论三轮，每个任务要 12 次大模型调用。",
      "本项目每个任务<b>恰好</b>一次竞价、一次分配、一次交叉校验，换来「成本是常数、质量不靠堆轮数」。</div>"
    ]);
  }

  function step(no, ttl, body, last) {
    return "<div class='step'><div class='no'>" + no + "</div><div class='bd'>" +
      "<div class='ttl'>" + esc(ttl) + (last ? " ✓" : "") + "</div>" + body + "</div></div>";
  }
  function bars(items, max, win) {
    return "<div class='bars'>" + (items || []).map(function (x) {
      var w = max > 0 ? Math.max(2, Math.round((x.value / max) * 100)) : 0;
      var isWin = win && x.value === max;
      return "<div class='bar-row" + (isWin ? " win" : "") + "'><span class='lab'>" + esc(x.agent) + "</span>" +
        "<span class='bar-track'><span class='bar-fill' data-w='" + w + "' style='width:0'></span></span>" +
        "<span class='val'>" + num(x.value, 3) + "</span></div>";
    }).join("") + "</div>";
  }

  /* ---------------- ④ 成本对比 ---------------- */
  function viewCost() {
    var r = state.replay || {};
    var g3c = ((r.g3 || {}).cost) || {};
    var g2c = ((r.debate || {}).cost) || {};
    var maxTok = Math.max(g3c.total_tokens || 0, g2c.total_tokens || 0, 1);
    var maxCall = Math.max(g3c.llm_calls || 0, g2c.llm_calls || 0, 1);
    var dTok = pctDown(g2c.total_tokens, g3c.total_tokens);
    var dCall = pctDown(g2c.llm_calls, g3c.llm_calls);

    var hero = join([
      "<div class='card hero'>",
        "<div class='hl'><div class='big'>↓" + (dCall == null ? "—" : dCall + "%") + "</div>",
          "<div class='lead'>大模型调用次数</div>",
          "<div class='sub'>" + num(g3c.llm_calls) + " 次 &nbsp;vs&nbsp; " + num(g2c.llm_calls) + " 次</div></div>",
        "<div class='arrow'>▸</div>",
        "<div class='hr'><div class='big2'>↓" + (dTok == null ? "—" : dTok + "%") + "</div>",
          "<div class='lead'>token 消耗</div>",
          "<div class='sub'>" + num(g3c.total_tokens) + " &nbsp;vs&nbsp; " + num(g2c.total_tokens) + "</div></div>",
      "</div>"
    ]);

    var head = join([
      "<div class='grid k3'>",
        card("大模型调用", num(g3c.llm_calls) + " <span class='muted' style='font-size:14px'>vs " + num(g2c.llm_calls) + "</span>",
             "OH-CoBid vs Debate · 减少 " + (dCall == null ? "—" : dCall + "%"), false),
        card("token 消耗", num(g3c.total_tokens) + " <span class='muted' style='font-size:14px'>vs " + num(g2c.total_tokens) + "</span>",
             "减少 " + (dTok == null ? "—" : dTok + "%"), false),
        card("协商消息", num(g3c.messages_sent) + " <span class='muted' style='font-size:14px'>vs " + num(g2c.messages_sent) + "</span>",
             "<span class='warnline'>消息条数我们更多——优化的是大模型调用，不是消息</span>", true),
      "</div>"
    ]);

    var rows = join([
      costRow("OH-CoBid G3", "一次竞价 · 一次分配 · 一次交叉校验", "g3", g3c.total_tokens, maxTok, g3c.llm_calls, maxCall),
      costRow("Debate（1 轮）", "三个 Agent 各自作答 + 汇总", "g2", g2c.total_tokens, maxTok, g2c.llm_calls, maxCall)
    ]);

    var agg = aggregateTable();

    return join([
      hero,
      head,
      "<div class='card' style='margin-top:16px'><h3>同一个任务的代价对比</h3>",
      "<div class='cap'>任务 " + esc((r.task || {}).task_id || "") + " · 两条都是真实 artifact，不是示意</div>",
      rows,
      "<div class='inline' style='margin-top:6px'>",
        "<span class='badge ok'>↓ 调用次数减少 " + (dCall == null ? "—" : dCall + "%") + "</span>",
        "<span class='badge ok'>↓ token 消耗降低 " + (dTok == null ? "—" : dTok + "%") + "</span>",
      "</div></div>",
      "<div class='card' style='margin-top:16px'><h3>全量均值（30 任务 × 6 方法）</h3>",
      "<div class='cap'>直接读 summary.json，前端不重算</div>", agg, "</div>",
      "<div class='note' style='margin-top:16px'><span class='t'>优势是有条件的</span>",
      "成本优势来自结构化 Bid 机制——<b>竞价不调用大模型</b>；如果竞价也走模型，成本会显著上升。",
      "另外在一轮配置下我们的消息条数反而更多（4 对 3），这是三个通信阶段的结构性结果，",
      "我们不打算靠调参把它「修」好看。<b>不代表所有任务场景都一定更优。</b></div>"
    ]);
  }

  function pctDown(from, to) {
    if (!from || to == null) return null;
    return Math.round((1 - to / from) * 100);
  }

  function costRow(name, sub, cls, tokens, maxTok, calls, maxCall) {
    var w = Math.max(3, Math.round((tokens / maxTok) * 100));
    return "<div class='cost-row'><div class='name'><b>" + esc(name) + "</b><span>" + esc(sub) + "</span></div>" +
      "<div class='cost-track'><div class='cost-fill " + cls + "' data-w='" + w + "' style='width:0'></div></div>" +
      "<div class='cost-num'><b>" + num(tokens) + "</b> tokens　·　<b>" + num(calls) + "</b> 次调用</div></div>";
  }

  function aggregateTable() {
    var methods = ((state.cost || {}).methods) || {};
    var keys = Object.keys(methods);
    if (!keys.length) return "<div class='muted'>summary.json 未找到或格式不符，已跳过。</div>";
    var rows = keys.map(function (k) {
      var m = methods[k] || {};
      return "<tr><td>" + esc(k) + "</td>" +
        "<td>" + num(m.task_success_rate, 3) + "</td>" +
        "<td>" + num(m.mean_llm_calls, 2) + "</td>" +
        "<td>" + num(m.mean_total_tokens, 1) + "</td>" +
        "<td>" + num(m.mean_messages_sent, 2) + "</td></tr>";
    }).join("");
    return "<table><thead><tr><th>方法</th><th>成功率</th><th>调用/次</th><th>tokens</th><th>协商消息</th></tr></thead>" +
      "<tbody>" + rows + "</tbody></table>";
  }

  /* ---------------- 任务选择器 ---------------- */
  function taskSelect() {
    var opts = state.tasks.map(function (t) {
      var sel = (t.task_id === state.taskId) ? " selected" : "";
      return "<option value='" + esc(t.task_id) + "'" + sel + ">" + esc(t.task_id) + " · " + esc(t.category) + "</option>";
    }).join("");
    return "<select id='task-pick' onchange='window.__v2pick(this.value)'>" + opts + "</select>";
  }

  /* ---------------- 动画 ---------------- */
  function animate() {
    var fills = document.querySelectorAll("#view .bar-fill[data-w]");
    fills.forEach(function (f) { f.style.width = f.getAttribute("data-w") + "%"; });
    var steps = document.querySelectorAll("#view .step");
    steps.forEach(function (s, i) {
      setTimeout(function () { s.classList.add("on"); }, 180 * i);
    });
    var costs = document.querySelectorAll("#view .cost-fill[data-w]");
    costs.forEach(function (f) {
      setTimeout(function () { f.style.width = f.getAttribute("data-w") + "%"; }, 120);
    });
  }

  /* ---------------- 路由 ---------------- */
  function route() {
    var p = (location.hash || "#/overview").replace(/^#\//, "");
    if (!TITLES[p]) p = "overview";
    document.querySelectorAll("#nav a").forEach(function (a) {
      a.classList.toggle("on", a.getAttribute("data-p") === p);
    });
    el("page-title").textContent = TITLES[p][0];
    el("page-sub").textContent = TITLES[p][1];
    var v = el("view");
    if (p === "overview") v.innerHTML = viewOverview();
    else if (p === "topology") v.innerHTML = viewTopology();
    else if (p === "negotiation") v.innerHTML = viewNegotiation();
    else v.innerHTML = viewCost();
    animate();
  }

  window.__v2pick = function (id) {
    state.taskId = id;
    getJSON("/api/replay?task=" + encodeURIComponent(id)).then(function (r) {
      state.replay = r; route();
    });
  };
  window.__v2play = function () {
    var steps = document.querySelectorAll("#view .step");
    steps.forEach(function (s) { s.classList.remove("on"); });
    var fills = document.querySelectorAll("#view .bar-fill[data-w]");
    fills.forEach(function (f) { f.style.width = "0"; });
    setTimeout(animate, 120);
  };

  /* ---------------- 启动 ---------------- */
  Promise.all([getJSON("/api/overview"), getJSON("/api/tasks"), getJSON("/api/cost")])
    .then(function (res) {
      state.overview = res[0];
      state.tasks = (res[1].tasks || []);
      state.cost = res[2];
      state.taskId = (state.tasks[0] || {}).task_id || "";
      return getJSON("/api/replay?task=" + encodeURIComponent(state.taskId));
    })
    .then(function (r) {
      state.replay = r;
      paintChrome();
      window.addEventListener("hashchange", route);
      route();
    })
    .catch(function (e) {
      el("view").innerHTML = "<div class='card'>读取 artifact 失败：" + esc(e && e.message) + "</div>";
    });
})();
