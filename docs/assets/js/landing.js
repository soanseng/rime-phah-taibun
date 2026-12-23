// 全站共用 (導覽、安裝頁籤、下載按鈕、FAQ)。免 jQuery：CDN 連袂著嘛會當用。
document.documentElement.classList.add('js');

(function () {
  const ready = (fn) =>
    document.readyState === 'loading' ? document.addEventListener('DOMContentLoaded', fn) : fn();

  const RELEASES = 'https://github.com/soanseng/rime-phah-taibun/releases/latest';
  const TRIME_RELEASES = 'https://github.com/soanseng/rime-trime-taigi/releases/latest';

  // 用裝置判斷愛予人看佗一个平台的安裝法；判斷無的 (iOS、毋知的) 就維持 Windows。
  function detectOs() {
    const ua = navigator.userAgent || '';
    const platform = (navigator.userAgentData && navigator.userAgentData.platform) || navigator.platform || '';
    if (/Android/i.test(ua)) return 'android';
    if (/iPhone|iPad|iPod/i.test(ua)) return null;
    if (/Win/i.test(platform) || /Windows/i.test(ua)) return 'windows';
    if (/Mac/i.test(platform)) return 'macos';
    if (/Linux|X11|CrOS/i.test(platform + ua)) return 'linux';
    return null;
  }

  ready(function () {
    const header = document.querySelector('[data-elevate]');
    const navToggle = document.querySelector('.nav-toggle');
    const siteNav = document.getElementById('site-nav');

    const elevateHeader = () => {
      if (header) header.classList.toggle('is-elevated', window.scrollY > 8);
    };
    elevateHeader();
    window.addEventListener('scroll', elevateHeader, { passive: true });

    const setNavOpen = (open) => {
      if (!siteNav || !navToggle) return;
      siteNav.classList.toggle('is-open', open);
      navToggle.setAttribute('aria-expanded', String(open));
    };
    if (navToggle && siteNav) {
      navToggle.addEventListener('click', () => setNavOpen(!siteNav.classList.contains('is-open')));
      siteNav.querySelectorAll('a').forEach((a) => a.addEventListener('click', () => setNavOpen(false)));
    }

    // 「工具」下拉：點擊／鍵盤開關（滑鼠 hover 由 CSS 處理），外面點一下抑是 Esc 收起來
    const groups = Array.from(document.querySelectorAll('.nav-group'));
    const setGroup = (group, open) => {
      group.classList.toggle('is-open', open);
      const btn = group.querySelector('.nav-group-btn');
      if (btn) btn.setAttribute('aria-expanded', String(open));
    };
    const closeGroups = () => groups.forEach((g) => setGroup(g, false));
    groups.forEach((group) => {
      group.classList.toggle('is-current', group.querySelector('[aria-current="page"]') !== null);
      const btn = group.querySelector('.nav-group-btn');
      if (!btn) return;
      btn.addEventListener('click', (ev) => {
        ev.stopPropagation();
        const open = !group.classList.contains('is-open');
        closeGroups();
        setGroup(group, open);
      });
      // :focus-within 會共選單撐開，aria-expanded 嘛愛綴咧變
      group.addEventListener('focusin', () => btn.setAttribute('aria-expanded', 'true'));
      group.addEventListener('focusout', (ev) => {
        if (!group.contains(ev.relatedTarget) && !group.classList.contains('is-open')) {
          btn.setAttribute('aria-expanded', 'false');
        }
      });
    });
    document.addEventListener('click', closeGroups);
    document.addEventListener('keydown', (ev) => {
      if (ev.key !== 'Escape') return;
      closeGroups();
      // 焦點佇下拉內底就收轉去按鈕外
      const active = document.activeElement;
      if (active && active.closest && active.closest('.nav-group')) active.blur();
    });

    // 安裝頁籤：照裝置先開對的作業系統；「我要在 Android 打台文」這款連結 (data-install-tab) 嘛會直接切過去
    document.querySelectorAll('[data-tabs]').forEach((tabs) => {
      const buttons = Array.from(tabs.querySelectorAll('[role="tab"]'));
      const panels = Array.from(tabs.querySelectorAll('[role="tabpanel"]'));
      const select = (name) => {
        const target = buttons.find((b) => b.dataset.tab === name);
        if (!target) return;
        buttons.forEach((b) => {
          b.setAttribute('aria-selected', String(b === target));
          b.tabIndex = b === target ? 0 : -1;
        });
        panels.forEach((p) => {
          const on = p.id === `panel-${name}`;
          p.hidden = !on;
          p.classList.toggle('is-active', on);
        });
      };
      buttons.forEach((b, i) => {
        b.addEventListener('click', () => select(b.dataset.tab));
        b.addEventListener('keydown', (ev) => {
          const step = { ArrowRight: 1, ArrowLeft: -1 }[ev.key];
          if (!step) return;
          const next = buttons[(i + step + buttons.length) % buttons.length];
          next.focus();
          select(next.dataset.tab);
          ev.preventDefault();
        });
      });
      const initial = buttons.find((b) => b.getAttribute('aria-selected') === 'true');
      select(detectOs() || (initial && initial.dataset.tab));
      document.querySelectorAll('[data-install-tab]').forEach((a) =>
        a.addEventListener('click', () => select(a.dataset.installTab))
      );
    });

    // 下載按鈕：預設連去最新正式版；知影平台就直接送去對的檔案抑是安裝步驟
    const downloads = {
      windows: { href: `${RELEASES}/download/PhahTaiBunSetup.exe`, text: '下載 Windows 安裝包' },
      android: { href: TRIME_RELEASES, text: '下載 Android APK' },
      macos: { href: '#install', text: '看 macOS 安裝步驟' },
      linux: { href: '#install', text: '看 Linux 安裝步驟' },
    };
    const choice = downloads[detectOs()];
    if (choice) {
      document.querySelectorAll('[data-download]').forEach((a) => {
        a.href = choice.href;
        a.textContent = choice.text;
      });
    }

    const faq = Array.from(document.querySelectorAll('.faq-list details'));
    faq.forEach((d) =>
      d.addEventListener('toggle', () => {
        if (d.open) faq.filter((o) => o !== d).forEach((o) => o.removeAttribute('open'));
      })
    );

    document.querySelectorAll('.copy-prompt').forEach((button) =>
      button.addEventListener('click', async () => {
        const target = document.querySelector(button.dataset.copyTarget);
        try {
          await navigator.clipboard.writeText(target.textContent.trim());
          button.classList.add('is-copied');
          button.textContent = '已複製';
          setTimeout(() => {
            button.classList.remove('is-copied');
            button.textContent = '複製 prompt';
          }, 1800);
        } catch {
          button.textContent = '請手動複製';
        }
      })
    );

    const barRows = document.querySelectorAll('.wl-row, .rank-row');
    if ('IntersectionObserver' in window && barRows.length) {
      const io = new IntersectionObserver(
        (entries) => {
          entries.forEach((entry) => {
            if (entry.isIntersecting) {
              entry.target.classList.add('inview');
              io.unobserve(entry.target);
            }
          });
        },
        { threshold: 0.4 }
      );
      barRows.forEach((row) => io.observe(row));
    } else {
      barRows.forEach((row) => row.classList.add('inview'));
    }
  });
})();
