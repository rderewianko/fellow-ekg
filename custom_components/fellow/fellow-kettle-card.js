/*
 * Fellow kettle dashboard card: custom:fellow-kettle-card
 *
 *   type: custom:fellow-kettle-card
 *   entity: water_heater.fellow_kettle
 *   name: Kettle          # optional
 *
 * Served and loaded by the Fellow integration; no resource to add. Everything
 * it shows comes from the water heater entity's state and attributes.
 */
const CARD_VERSION = "1.0.1";

const STYLE = `
  ha-card { padding: 16px; container-type: inline-size; }
  .head { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
  .name { font-size: 1.1em; font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .chip { font-size: 0.8em; padding: 2px 10px; border-radius: 12px;
          background: var(--secondary-background-color); color: var(--secondary-text-color); white-space: nowrap; }
  .chip.active { background: var(--state-water_heater-heat-color, var(--warning-color, #ff9800)); color: #fff; }
  .chip.hold { background: var(--state-water_heater-active-color, var(--info-color, #039be5)); color: #fff; }
  .temps { display: flex; align-items: center; justify-content: space-between; margin: 16px 0 8px; }
  .current { font-size: 2.8em; font-weight: 300; line-height: 1; }
  .target { display: flex; align-items: center; gap: 4px; color: var(--secondary-text-color); }
  .target .value { min-width: 4.5em; text-align: center; }
  .status { color: var(--secondary-text-color); min-height: 1.4em; }
  /* Scales with the card's width so the five default presets fit on one line; more or longer ones wrap. */
  .presets { display: flex; flex-wrap: wrap; gap: 6px 0.35em; margin: 12px 0;
             font-size: clamp(10px, calc((100cqi - 10px) / 29), 14px); }
  .presets button { border: 1px solid var(--divider-color); background: none; color: var(--primary-text-color);
                    border-radius: 16px; padding: 6px 0.6em; cursor: pointer; font: inherit;
                    white-space: nowrap; }
  .presets button.selected { border-color: var(--primary-color); color: var(--primary-color); }
  .actions { display: flex; gap: 8px; }
  .actions button, .step { border: none; border-radius: 8px; padding: 8px 16px; cursor: pointer; font: inherit; }
  .boil { background: var(--primary-color); color: var(--text-primary-color, #fff); flex: 1; }
  .stop { background: var(--secondary-background-color); color: var(--primary-text-color); flex: 1; }
  .step { background: var(--secondary-background-color); color: var(--primary-text-color); padding: 4px 10px; }
  button:disabled { opacity: 0.5; cursor: default; }
  .warning { color: var(--error-color); }
`;

class FellowKettleCard extends HTMLElement {
  setConfig(config) {
    if (!config || !config.entity || !config.entity.startsWith("water_heater.")) {
      throw new Error("Set entity to the kettle's water_heater entity");
    }
    this._config = config;
    this._built = false;
  }

  set hass(hass) {
    this._hass = hass;
    if (!this._built) this._build();
    this._update();
  }

  static getStubConfig(hass) {
    const entity = Object.keys(hass.states).find(
      (id) => id.startsWith("water_heater.") && hass.entities?.[id]?.platform === "fellow"
    );
    return { entity: entity || "water_heater.fellow_kettle" };
  }

  static getConfigForm() {
    return {
      schema: [
        { name: "entity", required: true, selector: { entity: { domain: "water_heater", integration: "fellow" } } },
        { name: "name", selector: { text: {} } },
      ],
    };
  }

  getCardSize() {
    return 4;
  }

  getGridOptions() {
    // "auto" sizes the grid cell to the card, however many lines the presets take.
    return { columns: 12, min_columns: 6, rows: "auto", min_rows: 4 };
  }

  _build() {
    const root = this.shadowRoot || this.attachShadow({ mode: "open" });
    root.innerHTML = `
      <style>${STYLE}</style>
      <ha-card>
        <div class="head"><div class="name"></div><div class="chip"></div></div>
        <div class="temps">
          <div class="current"></div>
          <div class="target">
            <button class="step" data-step="-1" aria-label="Lower target">−</button>
            <span class="value"></span>
            <button class="step" data-step="1" aria-label="Raise target">+</button>
          </div>
        </div>
        <div class="status"></div>
        <div class="presets"></div>
        <div class="actions">
          <button class="boil">Boil</button>
          <button class="stop">Stop</button>
        </div>
      </ha-card>`;
    this._el = {
      name: root.querySelector(".name"),
      chip: root.querySelector(".chip"),
      current: root.querySelector(".current"),
      target: root.querySelector(".target .value"),
      status: root.querySelector(".status"),
      presets: root.querySelector(".presets"),
      boil: root.querySelector(".boil"),
      stop: root.querySelector(".stop"),
    };
    root.querySelectorAll(".step").forEach((b) =>
      b.addEventListener("click", () => this._step(Number(b.dataset.step)))
    );
    this._el.boil.addEventListener("click", () => this._call("water_heater", "turn_on"));
    this._el.stop.addEventListener("click", () => this._call("water_heater", "turn_off"));
    this._presetKey = null;
    this._built = true;
  }

  get _unit() {
    return this._hass?.config?.unit_system?.temperature || "°C";
  }

  _fmt(value) {
    if (value === null || value === undefined || Number.isNaN(Number(value))) return "–";
    return `${Number(value).toFixed(this._unit === "°F" ? 0 : 1)} ${this._unit}`;
  }

  _update() {
    const stateObj = this._hass.states[this._config.entity];
    const el = this._el;
    if (!stateObj) {
      el.name.textContent = this._config.entity;
      el.status.textContent = "Entity not found";
      el.status.className = "status warning";
      return;
    }
    const a = stateObj.attributes;
    const unavailable = stateObj.state === "unavailable";
    el.name.textContent = this._config.name || a.friendly_name || "Kettle";

    const mode = a.kettle_mode || (unavailable ? "Unavailable" : "Off");
    el.chip.textContent = mode;
    el.chip.className = "chip" + (mode === "Heat" || mode === "StartupToTempr" ? " active" : mode === "Hold" ? " hold" : "");

    el.current.textContent = a.docked === false ? "Lifted" : this._fmt(a.current_temperature);
    el.target.textContent = this._fmt(a.temperature);

    el.status.className = "status";
    if (a.time_to_target) {
      const mins = Math.max(1, Math.round(a.time_to_target / 60));
      el.status.textContent = `Ready in about ${mins} min`;
    } else if (mode === "Hold" && a.hold_ends) {
      const left = Math.round((new Date(a.hold_ends) - Date.now()) / 60000);
      el.status.textContent = left > 0 ? `Holding for ${left} more min` : "Holding";
    } else if (mode === "Heat") {
      el.status.textContent = "Heating";
    } else {
      el.status.textContent = "";
    }

    this._renderPresets(a.brew_presets || {}, a.temperature);
    el.boil.disabled = unavailable || a.docked === false;
    el.stop.disabled = unavailable;
  }

  _renderPresets(presets, target) {
    const key = JSON.stringify(presets);
    if (key !== this._presetKey) {
      this._presetKey = key;
      const box = this._el.presets;
      box.replaceChildren();
      for (const [name, temp] of Object.entries(presets)) {
        const b = document.createElement("button");
        b.textContent = name; // textContent: preset names are user text
        b.title = `Boil to ${temp}°`;
        b.dataset.temp = String(temp);
        b.addEventListener("click", () => this._call("fellow", "heat_to", { preset: name }));
        box.appendChild(b);
      }
      box.style.display = box.children.length ? "" : "none";
    }
    for (const b of this._el.presets.children) {
      b.classList.toggle("selected", Math.abs(Number(b.dataset.temp) - Number(target)) < 0.3);
    }
  }

  _step(direction) {
    const a = this._hass.states[this._config.entity]?.attributes;
    if (!a || a.temperature === undefined) return;
    const step = this._unit === "°F" ? 1 : 0.5;
    const next = Math.min(a.max_temp, Math.max(a.min_temp, Number(a.temperature) + direction * step));
    this._call("water_heater", "set_temperature", { temperature: next });
  }

  _call(domain, service, data = {}) {
    this._hass.callService(domain, service, { entity_id: this._config.entity, ...data }).catch((err) => {
      this._el.status.textContent = err.message || String(err);
      this._el.status.className = "status warning";
    });
  }
}

if (!customElements.get("fellow-kettle-card")) {
  customElements.define("fellow-kettle-card", FellowKettleCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "fellow-kettle-card",
    name: "Fellow Kettle",
    description: "Temperature, boil progress, brew presets and Boil/Stop for a Fellow kettle.",
    documentationURL: "https://github.com/rderewianko/fellow-ekg#dashboard-card",
  });
  console.info(`%c FELLOW-KETTLE-CARD %c ${CARD_VERSION} `, "background:#333;color:#fff", "");
}
