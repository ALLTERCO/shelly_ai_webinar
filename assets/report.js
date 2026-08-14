(() => {
  "use strict";

  document.documentElement.classList.add("is-enhanced");

  const catalog = document.querySelector(".passports");
  if (catalog) {
    const devices = [...catalog.querySelectorAll(":scope > .passport")];
    const tools = document.createElement("div");
    tools.className = "catalog-tools";
    const input = document.createElement("input");
    input.type = "search";
    input.placeholder = "Find a device by name, product, ID, address or status";
    input.autocomplete = "off";
    input.setAttribute("aria-label", "Find a device");
    const count = document.createElement("output");
    count.setAttribute("aria-live", "polite");
    const collapse = document.createElement("button");
    collapse.type = "button";
    collapse.textContent = "Expand all";

    const records = [...catalog.querySelectorAll(".device-record")];
    const updateToggle = () => {
      const allOpen = records.length > 0 && records.every((record) => record.open);
      collapse.textContent = allOpen ? "Collapse all" : "Expand all";
    };

    const update = () => {
      const query = input.value.trim().toLocaleLowerCase();
      let visible = 0;
      for (const device of devices) {
        const match = !query || device.textContent.toLocaleLowerCase().includes(query);
        device.hidden = !match;
        if (match) visible += 1;
      }
      count.value = `${visible} of ${devices.length}`;
      count.textContent = count.value;
    };
    input.addEventListener("input", update);
    collapse.addEventListener("click", () => {
      const open = !records.every((record) => record.open);
      for (const record of records) record.open = open;
      updateToggle();
    });
    for (const record of records) record.addEventListener("toggle", updateToggle);
    tools.append(input, count, collapse);
    catalog.before(tools);
    update();
    updateToggle();
  }

  const tables = [...document.querySelectorAll("table")];

  for (const table of tables) {
    const labels = [...table.querySelectorAll("thead th")].map((cell) => cell.textContent.trim());
    if (!labels.length) continue;
    table.classList.add("table-mobile-ready");
    for (const row of table.tBodies[0]?.rows || []) {
      [...row.cells].forEach((cell, index) => {
        cell.dataset.label = labels[index] || "Value";
        if (!cell.querySelector(":scope > .mobile-value")) {
          const value = document.createElement("div");
          value.className = "mobile-value";
          while (cell.firstChild) value.append(cell.firstChild);
          cell.append(value);
        }
      });
    }
  }

  for (const table of document.querySelectorAll("table[data-filterable], #devices, #index + .table-scroll table")) {
    const region = table.closest(".table-scroll");
    const rows = [...(table.tBodies[0]?.rows || [])].filter((row) => !row.querySelector("td[colspan]"));
    if (!region || !rows.length) continue;

    const tools = document.createElement("div");
    tools.className = "table-tools";
    const input = document.createElement("input");
    input.type = "search";
    input.placeholder = "Filter devices by name, ID, address or status";
    input.autocomplete = "off";
    input.setAttribute("aria-label", "Filter devices");
    const count = document.createElement("output");
    count.className = "table-count";
    count.setAttribute("aria-live", "polite");
    const clear = document.createElement("button");
    clear.type = "button";
    clear.textContent = "Clear";
    clear.hidden = true;

    const update = () => {
      const query = input.value.trim().toLocaleLowerCase();
      let visible = 0;
      for (const row of rows) {
        const match = !query || row.textContent.toLocaleLowerCase().includes(query);
        row.hidden = !match;
        if (match) visible += 1;
      }
      count.value = `${visible} of ${rows.length} devices`;
      count.textContent = count.value;
      clear.hidden = !query;
    };

    input.addEventListener("input", update);
    clear.addEventListener("click", () => {
      input.value = "";
      update();
      input.focus();
    });
    tools.append(input, count, clear);
    region.before(tools);
    update();
  }
})();
