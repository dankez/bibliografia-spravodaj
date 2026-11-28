(() => {
  try {
    const mobile = window.matchMedia('(max-width: 1023px)');
    const stored = localStorage.getItem('sss-theme');
    const safeTheme = ['default', 'dark', 'warm'].includes(stored) ? stored : 'default';
    const applyTheme = () => {
      // Na mobile vypneme iba tmavý režim (warm je svetlá téma, zostáva)
      document.documentElement.dataset.theme = mobile.matches && safeTheme === 'dark' ? 'default' : safeTheme;
    };
    applyTheme();
    mobile.addEventListener?.('change', applyTheme);
  } catch {
    document.documentElement.dataset.theme = 'default';
  }
})();
