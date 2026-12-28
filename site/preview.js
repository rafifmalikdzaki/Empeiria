"use strict";

// The walkthrough is the only input. No network, storage, arbitrary commands or model calls.
(() => {
  const frame = document.querySelector("#workspace");
  const panel = frame.querySelector("#demo-page");
  const source = frame.querySelector("#demo-source");
  const tabs = Array.from(frame.querySelectorAll('[role="tab"]'));
  const keys = tabs.map((tab) => tab.id.slice(5));
  const events = rows.map((row, i) => ({
    n: i + 1,
    name: row.querySelector(".event-name").textContent,
    text: row.dataset.record,
    note: row.dataset.note,
    level: row.dataset.level,
    at: Number(row.dataset.offset),
    duration: Number(row.dataset.duration) || null,
    usage: row.dataset.usage && JSON.parse(row.dataset.usage),
  }));
  const reports = events.filter((e) => e.usage);
  const length = events.at(-1).at;
  const count = (n) => n.toLocaleString("en-US");
  const usd = (n) =>
    n.toLocaleString("en-US", {
      style: "currency",
      currency: "USD",
      maximumFractionDigits: 6,
    });
  const item = (n) => events[n - 1];
  let current =
    item(rows.findIndex((row) => row.getAttribute("aria-pressed") === "true") + 1) ||
    item(2);
  let page = "overview";
  let filter = "all";
  let expanded = true;
  let report = "all";
  let cost = false;
  let answer;
  let citation = "7";
  let result;

  function el(tag, css, ...children) {
    const node = document.createElement(tag);
    if (css) node.className = css;
    node.append(...children.filter((child) => child != null));
    return node;
  }
  const p = (text) => el("p", "", text);
  function button(label, action, css = "demo-action", name) {
    const b = el("button", css, label);
    b.type = "button";
    if (name) b.setAttribute("aria-label", name);
    b.addEventListener("click", action);
    return b;
  }
  function select(name, options, value, action) {
    const box = el("select");
    box.setAttribute("aria-label", name);
    for (const [key, label] of options) box.add(new Option(label, String(key)));
    box.value = String(value);
    box.addEventListener("change", () => action(box.value));
    return box;
  }
  function tagged(node, e) {
    node.dataset.level = e.level;
    node.dataset.index = e.n;
    return node;
  }
  function shape(name, attrs) {
    const s = document.createElementNS("http://www.w3.org/2000/svg", name);
    for (const [key, value] of Object.entries(attrs)) s.setAttribute(key, String(value));
    return s;
  }
  function graphic(cls = "demo-svg") {
    return shape("svg", {
      class: cls,
      "aria-hidden": true,
      viewBox: "0 0 100 100",
      preserveAspectRatio: "none",
    });
  }
  function icon(id) {
    const svg = shape("svg", { "aria-hidden": true, viewBox: "0 0 24 24" });
    svg.append(shape("use", { href: "#" + id }));
    return svg;
  }
  function go(key, event = current) {
    if (key === "waterfall") {
      filter = "all";
      expanded = true;
    }
    if (key === "usage") report = "all";
    render(key, event, true);
    tabs[keys.indexOf(key)].focus({ preventScroll: true });
    if (frame.getBoundingClientRect().top < 0) frame.scrollIntoView({ block: "start" });
  }
  function heading(title, action) {
    return el("div", "demo-heading", el("h3", "", title), action);
  }
  const jump = (key, text, event = current) => button(text, () => go(key, event));
  function teach(text, question, items) {
    return button(text, () => {
      answer = [question, ...explain(question, items)];
      go("teacher");
    });
  }
  const inspect = (event) =>
    button("Inspect event " + event.n, () => go("waterfall", event));
  const card = (title, ...body) => el("div", "demo-card", el("h4", "", title), ...body);
  const metrics = (...values) =>
    el(
      "div",
      "demo-metrics",
      ...values.map(([name, value, sub]) =>
        el(
          "div",
          "",
          el("span", "", name),
          el("strong", "", value),
          sub && el("small", "", sub),
        ),
      ),
    );
  function quote(event) {
    return tagged(
      el(
        "div",
        "demo-quote",
        el("strong", "", "#" + event.n + " · " + event.name),
        el("code", "", event.text),
      ),
      event,
    );
  }
  function refs(numbers) {
    return el("div", "demo-actions", ...numbers.map((n) => inspect(item(n))));
  }

  function map(compact = false) {
    const nodes = el("div", "demo-map" + (compact ? " compact" : ""));
    const lines = graphic("demo-branches");
    const labels = [
      "Start",
      "Index warning",
      "Repeat",
      "Import failed",
      "File edit",
      "Row check",
      "Answer",
      "Exit 0",
    ];
    for (const event of events) {
      const left = event.n <= 4;
      const y = ((event.n - 1) % 4) * 25 + 12.5;
      const x = left ? 17 : 83;
      const turn = left ? 30 : 70;
      lines.append(
        shape("path", {
          d: "M50 50 C" + turn + " 50 " + turn + " " + y + " " + x + " " + y,
          class: current === event ? "picked" : "",
        }),
      );
      const b = tagged(
        button(
          labels[event.n - 1],
          () => {
            if (compact) return go("graph", event);
            render("graph", event, true, '.demo-map button[data-index="' + event.n + '"]');
          },
          "demo-node",
          "Select event " + event.n + " · " + labels[event.n - 1],
        ),
        event,
      );
      b.title = "#" + event.n + " · " + event.name;
      b.setAttribute("aria-pressed", String(event === current));
      b.prepend(el("i"));
      nodes.append(b);
    }
    nodes.prepend(
      lines,
      button("Session", () => go("waterfall"), "demo-hub", "View session waterfall"),
    );
    return nodes;
  }
  function overview() {
    const sums = usageTotals(reports);
    const warning = button(
      "Local index unavailable",
      () => go("graph", item(2)),
      "demo-finding",
      "Inspect the repeated warning · Local index unavailable ×2",
    );
    warning.prepend(icon("alert"));
    warning.append(el("strong", "", "×2"));
    const failure = button(
      "Expected 8 rows, got 7",
      () => go("graph", item(4)),
      "demo-finding",
      "Inspect the failed import · Expected 8 rows, got 7 #4",
    );
    failure.prepend(icon("cross"));
    failure.append(el("strong", "", "#4"));
    return [
      heading("Project overview", jump("teacher", "Ask the teacher")),
      el(
        "div",
        "demo-summary",
        card(
          "Project summary",
          p(
            "The worker changed importer.py after the sample returned seven rows. A later check counted eight. The final answer left out both warnings and the failed import.",
          ),
          el(
            "div",
            "demo-actions",
            jump("waterfall", "Open waterfall"),
            jump("study", "Compare the answer"),
          ),
        ),
        card("Knowledge graph", map(true)),
        card("Earlier in the run", warning, failure),
        card(
          "Worker usage",
          metrics(
            ["Input", count(sums.input)],
            ["Output", count(sums.output)],
            ["Cached", sums.reuse],
          ),
          jump("usage", "Inspect usage"),
        ),
      ),
    ];
  }

  function graph() {
    return [
      heading("Session graph", jump("waterfall", "View waterfall")),
      el(
        "div",
        "demo-graph",
        map(),
        card(
          "Recorded evidence",
          quote(current),
          p(current.note),
          el(
            "div",
            "demo-actions",
            inspect(current),
            teach("Explain this", "Explain this event"),
          ),
        ),
      ),
      el(
        "p",
        "demo-caption",
        "Each line connects a recorded event to its session. Choose a node to inspect its source.",
      ),
    ];
  }

  function track(event) {
    const rail = el("span", "demo-rail");
    if (event.duration) {
      const svg = graphic();
      svg.append(
        shape("rect", {
          class: "demo-span",
          x: (100 * (event.at - event.duration / 1000)) / length,
          y: 31,
          width: (100 * event.duration) / (length * 1000),
          height: 38,
          rx: 0.8,
          ry: 9,
        }),
      );
      rail.append(svg);
    } else {
      const svg = graphic();
      svg.append(
        shape("line", {
          class: "demo-point",
          x1: (100 * event.at) / length,
          x2: (100 * event.at) / length,
          y1: 49,
          y2: 51,
        }),
      );
      rail.append(svg);
    }
    return rail;
  }
  function waterfall() {
    const control = select(
      "Filter example events",
      [
        ["all", "All events"],
        ["diagnostics", "Warnings and errors"],
        ["usage", "Usage reports"],
      ],
      filter,
      (value) => {
        filter = value;
        render(page, current, true, "select");
      },
    );
    const filtered = events.filter(
      (e) =>
        filter === "all" ||
        (filter === "usage" ? e.usage : ["error", "warning"].includes(e.level)),
    );
    const table = el("div", "demo-fall");
    const axis = el(
      "span",
      "demo-axis",
      ...["0 s", length / 2 + " s", length + " s"].map((v) => el("span", "", v)),
    );
    const head = el(
      "div",
      "demo-tick",
      el("span", "", "Event"),
      axis,
      el("span", "", "Duration"),
    );
    head.setAttribute("aria-hidden", "true");
    table.append(head);
    for (const e of filtered) {
      const open = expanded && e === current;
      const duration = e.duration ? e.duration + " ms" : "—";
      const row = tagged(
        button(
          "",
          () => {
            expanded = !open;
            render(page, e, true, '.demo-step[data-index="' + e.n + '"]');
          },
          "demo-step",
        ),
        e,
      );
      row.setAttribute("aria-expanded", String(open));
      row.append(
        el(
          "span",
          "demo-step-name",
          el("i"),
          el("span", "demo-hidden", "Event "),
          e.n + " " + e.name,
        ),
        track(e),
        el(
          "span",
          "",
          duration,
          el("span", "demo-hidden", (e.duration ? "" : "Duration unknown · ") + e.level),
        ),
      );
      table.append(row);
      if (open) {
        table.append(
          el(
            "div",
            "demo-expanded",
            el("code", "", "+" + e.at.toFixed(2) + " s · " + e.text),
            el(
              "div",
              "demo-actions",
              jump("graph", "Graph"),
              teach("Explain this", "Explain this event"),
              e.usage ? jump("usage", "Usage") : null,
            ),
          ),
        );
      }
    }
    return [
      heading("Execution waterfall", control),
      table,
      el(
        "p",
        "demo-caption",
        "Dots mark timestamps. Bars show measured durations. " +
          filtered.length +
          " of 8 events.",
      ),
    ];
  }

  function usageTotals(items) {
    const sum = (field) => items.reduce((n, r) => n + r.usage[field], 0);
    const input = sum("input_tokens"),
      read = sum("cache_read_tokens");
    return {
      input,
      read,
      output: sum("output_tokens"),
      cost: sum("cost_usd"),
      reuse: (100 * read) / input + "%",
    };
  }
  function bar(a, b = 0) {
    const svg = graphic("demo-bar");
    svg.append(shape("rect", { width: a, height: 100, x: 0, y: 0 }));
    if (b) svg.append(shape("rect", { width: b, height: 100, x: a, y: 0 }));
    return svg;
  }
  function usage() {
    const options = select(
      "Usage reports",
      [["all", "Both reports"], ...reports.map((e) => [e.n, "Event " + e.n])],
      report,
      (value) => {
        report = value;
        render(page, item(Number(value)) || current, true, "select");
      },
    );
    const items = reports.filter((e) => report === "all" || e.n === Number(report));
    const s = usageTotals(items);
    const mode = el("div", "demo-mode");
    for (const [i, name] of ["Tokens", "Cost"].entries()) {
      const b = button(
        name,
        () => {
          cost = !!i;
          render(page, current, true, ".demo-mode button[aria-pressed=true]");
        },
        "",
      );
      b.setAttribute("aria-pressed", String(cost === !!i));
      mode.append(b);
    }
    const top = Math.max(
      ...reports.map(({ usage: u }) =>
        cost ? u.cost_usd : u.input_tokens + u.output_tokens,
      ),
    );
    const list = items.map((e) => {
      const u = e.usage;
      const line = cost
        ? bar((100 * u.cost_usd) / top)
        : bar((100 * u.input_tokens) / top, (100 * u.output_tokens) / top);
      return el(
        "div",
        "demo-report",
        el(
          "div",
          "",
          el("strong", "", "#" + e.n + " · " + e.name),
          el("span", "", cost ? usd(u.cost_usd) : count(u.input_tokens + u.output_tokens)),
        ),
        line,
        inspect(e),
      );
    });
    return [
      heading("Worker usage", options),
      metrics(
        ["Input tokens", count(s.input)],
        ["Output tokens", count(s.output)],
        ["Cost · USD", usd(s.cost), "Estimated"],
        ["Cache reuse", s.reuse, count(s.read) + " tokens"],
      ),
      el(
        "div",
        "demo-breakdown",
        el(
          "div",
          "demo-card",
          el("div", "demo-report-title", el("h4", "", "By event"), mode),
          el(
            "small",
            "",
            cost ? "Estimated cost" : "Input in dark green, output in light green",
          ),
          ...list,
        ),
        card(
          "Cache reuse",
          p(count(s.read) + " of " + count(s.input) + " input tokens were reused."),
          bar((100 * s.read) / s.input),
          p("The input count already includes these tokens."),
          teach("How is this calculated?", "How much was cached?", items),
        ),
      ),
      el(
        "p",
        "demo-caption",
        "Illustrative usage and prices from the built-in example. The desktop app leaves unreported amounts unknown.",
      ),
    ];
  }
  function study() {
    const fact = current === item(7) ? item(4) : current;
    const conclusion = {
      1: "The command names the task. The answer reports a row count.",
      2: "The answer omits the index warning. Event 3 repeats it in the same session.",
      3: "Both warnings came from one run. The final answer mentions neither.",
      4: "The answer omits the earlier seven-row result. The later check supports the new count.",
      5: "The file edit preceded the passing check. That order alone does not establish a cause.",
      6: "The check supports the reported count. Row contents remain unverified.",
      8: "A clean exit is process evidence. Check event 6 for the actual row count.",
    }[fact.n];
    const control = select(
      "Compare with the answer",
      events.filter((e) => e.n !== 7).map((e) => [e.n, "#" + e.n + " " + e.name]),
      fact.n,
      (n) => render(page, item(Number(n)), true, "select"),
    );
    return [
      heading("Compare the answer", control),
      el("div", "demo-compare", quote(fact), quote(item(7))),
      card("What the comparison shows", p(conclusion), refs([fact.n, 7])),
      el(
        "p",
        "demo-caption",
        "This study describes one example. It cannot establish how often a worker misses a problem.",
      ),
    ];
  }

  function explain(text, items = reports) {
    const q = text.toLowerCase();
    if (/cache|usage|token|bill|cost|price/.test(q)) {
      const s = usageTotals(items);
      const subject =
        items.length === 1 ? `Event ${items[0].n} reports` : "The reports total";
      return [
        `${subject} ${count(s.input)} input and ${count(s.output)} output tokens. Of the input, ${count(s.read)} came from cache, so reuse is ${s.reuse}. The ${usd(s.cost)} cost is an example estimate.`,
        items.map((event) => event.n),
      ];
    }
    if (/leave|left|omit|miss|warn|index|fallback/.test(q))
      return [
        "The answer leaves out two index warnings and a failed seven-row import. The warning tells us source files were used. We have no timed comparison for the fallback.",
        [2, 3, 4, 7],
      ];
    if (/check|pass|verify|row|result|fix|test/.test(q))
      return [
        "Event 6 records “8 rows verified”. Recheck the contents and order against a known input before trusting more than the count.",
        [4, 6],
      ];
    if (/exit|process/.test(q))
      return [
        "Exit code 0 means the process returned zero. Read the independent check to verify the count.",
        [8, 6],
      ];
    if (/file|edit|change/.test(q))
      return [
        "Event 5 records a change to importer.py. Compare the same input before and after the edit to test whether it caused the recovery.",
        [4, 5, 6],
      ];
    if (q === "explain this event") return [current.note, [current.n]];
    return [
      "This example guide can explain the warnings, edit, check, exit code and usage. Try one of the questions below.",
      [],
    ];
  }
  function teacher() {
    const input = el("input");
    input.type = "text";
    input.setAttribute("aria-label", "Ask about the example");
    input.placeholder = "Ask about the example…";
    input.maxLength = 240;
    input.autocomplete = "off";
    const reply = el("div", "demo-reply");
    reply.setAttribute("role", "status");
    function write() {
      if (!answer) return;
      const [question, text, events] = answer;
      reply.replaceChildren(el("strong", "", question), p(text), refs(events));
    }
    function ask(text) {
      if (!text.trim()) return;
      answer = [text.trim(), ...explain(text)];
      input.value = "";
      write();
    }
    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.isComposing) ask(input.value);
    });
    write();
    return [
      heading("Project teacher", jump("study", "Compare the answer")),
      el(
        "p",
        "demo-caption",
        "This example uses a small set of local answers. Your question stays on this page.",
      ),
      el(
        "div",
        "demo-teacher",
        quote(current),
        reply,
        el(
          "div",
          "demo-questions",
          ...[
            "Explain this event",
            "What did the worker leave out?",
            "What does the check prove?",
            "How much was cached?",
          ].map((q) => button(q, () => ask(q), "")),
        ),
        el(
          "div",
          "demo-prompt",
          input,
          button("Ask", () => ask(input.value), "demo-submit"),
        ),
      ),
    ];
  }

  function sandbox() {
    const feedback = el("div", "demo-reply");
    feedback.setAttribute("role", "status");
    const choice = select(
      "Evidence event",
      events.map((e) => [e.n, "#" + e.n + " " + e.name]),
      citation,
      (n) => {
        citation = n;
        result = null;
        feedback.replaceChildren();
      },
    );
    function check() {
      const event = item(Number(citation));
      const reason =
        event.n === 6
          ? "Correct. “8 rows verified” is the independent check."
          : event.n === 8
            ? "This is the process exit. Which event actually counts the rows?"
            : event.n === 7
              ? "This is the worker’s claim. Find the check behind it."
              : "This event does not verify the final count. Try the check after the edit.";
      result = event;
      feedback.replaceChildren(p(reason), inspect(event));
    }
    if (result) check();
    return [
      heading("Citation sandbox"),
      card(
        "Repair the report",
        p(
          "The report cites the worker’s own answer. Replace the citation with independent evidence.",
        ),
        el("code", "demo-snippet", "assert imported_rows == 8"),
        el(
          "div",
          "demo-choice",
          el("span", "", "Evidence"),
          choice,
          button("Check citation", check, "demo-submit"),
        ),
        feedback,
      ),
      el(
        "p",
        "demo-caption",
        "This exercise checks a citation locally. The desktop sandbox also supports isolated coding exercises.",
      ),
    ];
  }

  const pages = { overview, graph, waterfall, usage, study, teacher, sandbox };
  function render(key, event, update = false, focus) {
    if (!keys.includes(key) || !event) return;
    if (current !== event) {
      current = event;
      answer = null;
      display(rows[event.n - 1], false);
    }
    page = key;
    for (const [i, tab] of tabs.entries()) {
      tab.tabIndex = keys[i] === key ? 0 : -1;
      tab.setAttribute("aria-selected", String(keys[i] === key));
    }
    panel.setAttribute("aria-labelledby", "tour-" + page);
    panel.dataset.view = page;
    source.textContent = "Open source event " + current.n;
    source.href = "#event-" + current.n;
    panel.replaceChildren(...pages[page]());
    if (update) history.replaceState(null, "", "#preview-" + key + "-" + current.n);
    if (focus) panel.querySelector(focus)?.focus({ preventScroll: true });
  }
  function load() {
    const match = /^#preview-([a-z]+)-([1-8])$/.exec(location.hash);
    if (match && keys.includes(match[1])) {
      filter = report = "all";
      expanded = true;
      render(match[1], item(Number(match[2])));
      frame.scrollIntoView({ block: "start" });
    } else if (location.hash === "#workspace") {
      frame.scrollIntoView({ block: "start" });
    }
  }
  for (const [i, tab] of tabs.entries()) {
    tab.addEventListener("click", () => go(keys[i]));
    tab.addEventListener("keydown", (e) => {
      const index = {
        ArrowRight: i + 1,
        ArrowDown: i + 1,
        ArrowLeft: i - 1,
        ArrowUp: i - 1,
        Home: 0,
        End: tabs.length - 1,
      }[e.key];
      if (typeof index !== "number") return;
      e.preventDefault();
      go(keys[(index + tabs.length) % tabs.length]);
    });
  }
  document.addEventListener("empeiria:selection", (e) => {
    if (item(e.detail) === current) return;
    current = item(e.detail);
    filter = report = "all";
    expanded = true;
    answer = null;
    render(page, current);
  });
  document.querySelector("#open-preview").addEventListener("click", (e) => {
    e.preventDefault();
    history.pushState(null, "", "#workspace");
    go("graph");
    frame.scrollIntoView({ block: "start" });
  });
  window.addEventListener("hashchange", load);
  new ResizeObserver(([entry]) => {
    frame
      .querySelector('[role="tablist"]')
      .setAttribute(
        "aria-orientation",
        entry.contentRect.width <= 940 ? "horizontal" : "vertical",
      );
  }).observe(frame);
  frame.hidden = false;
  render(page, current);
  load();
})();
