(function () {
  const root = document.documentElement;
  const savedTheme = localStorage.getItem("navassist-theme") || "dark";
  root.dataset.theme = savedTheme;

  document.querySelectorAll("[data-theme-toggle]").forEach((button) => {
    button.textContent = savedTheme === "dark" ? "☀" : "☾";
    button.addEventListener("click", () => {
      const nextTheme = root.dataset.theme === "dark" ? "light" : "dark";
      root.dataset.theme = nextTheme;
      localStorage.setItem("navassist-theme", nextTheme);
      document.querySelectorAll("[data-theme-toggle]").forEach((toggle) => {
        toggle.textContent = nextTheme === "dark" ? "☀" : "☾";
      });
    });
  });

  window.NavAssistStore = {
    key: "navassist-logs",
    read() {
      try {
        return JSON.parse(localStorage.getItem(this.key) || "[]");
      } catch (error) {
        return [];
      }
    },
    write(logs) {
      localStorage.setItem(this.key, JSON.stringify(logs.slice(-120)));
    },
    add(entry) {
      const logs = this.read();
      logs.push({
        id: window.crypto?.randomUUID ? window.crypto.randomUUID() : String(Date.now()),
        time: new Date().toISOString(),
        ...entry,
      });
      this.write(logs);
    },
    clear() {
      localStorage.removeItem(this.key);
    },
  };
})();
