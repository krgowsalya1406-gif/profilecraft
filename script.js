(function () {
  "use strict";

  const BIO_MAX = 250;
  const NAME_MAX = 60;
  const DEFAULT_AVATAR = document.body.dataset.defaultAvatar;
  const FONT = 'Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif';

  const $ = (id) => document.getElementById(id);
  const form = $("profile-form");
  const nameInput = $("name"), bioInput = $("bio"), urlInput = $("image_url");
  const submitBtn = $("submit-btn"), resetBtn = $("reset-btn");
  const formError = $("form-error");
  const bioCount = $("bio-count");
  const cardSlot = $("card-slot"), cardActions = $("card-actions");
  const copyBtn = $("copy-btn"), downloadBtn = $("download-btn");

  // The last profile object returned by the Flask server. Copy and PNG export use this only.
  let serverProfile = null;

  /* ------------------------------------------------------------ helpers */
  const cpLength = (s) => Array.from(s).length; // code points, same as Python's len()
  const isHttps = (u) => /^https:\/\//i.test(u.trim());

  function toast(message, type) {
    const el = document.createElement("div");
    el.className = "toast " + (type || "");
    el.textContent = message;
    $("toasts").appendChild(el);
    setTimeout(() => {
      el.classList.add("out");
      setTimeout(() => el.remove(), 300);
    }, 3600);
  }

  // Show a remote image safely; fall back to the bundled avatar if it is blocked or broken.
  function setImage(img, url, onFallback) {
    img.dataset.fallback = "";
    img.onerror = function () {
      if (img.dataset.fallback !== "1") {
        img.dataset.fallback = "1";
        img.src = DEFAULT_AVATAR;
        if (onFallback) onFallback();
      }
    };
    if (url && isHttps(url)) img.src = url.trim();
    else img.src = DEFAULT_AVATAR;
  }

  /* ----------------------------------------------- advisory field hints */
  // These hints are a convenience only. Submissions are always sent to the server,
  // which is the single source of truth for validation.
  function setFieldError(field, message) {
    const wrap = document.querySelector('.field[data-field="' + field + '"]');
    const msg = $(field + "-msg");
    if (!wrap || !msg) return;
    wrap.classList.toggle("invalid", !!message);
    msg.textContent = message || "";
  }

  function clearAllErrors() {
    ["name", "bio", "image_url"].forEach((f) => setFieldError(f, ""));
    formError.hidden = true;
    formError.textContent = "";
  }

  function hintName() {
    const v = nameInput.value;
    if (cpLength(v.trim()) > NAME_MAX) setFieldError("name", "Name must not exceed " + NAME_MAX + " characters.");
    else setFieldError("name", "");
  }
  function hintBio() {
    const n = cpLength(bioInput.value.trim());
    if (n > BIO_MAX) setFieldError("bio", "Bio must not exceed " + BIO_MAX + " characters.");
    else setFieldError("bio", "");
  }
  function hintUrl() {
    const v = urlInput.value.trim();
    if (v && !isHttps(v)) setFieldError("image_url", "Image URL must start with https://.");
    else setFieldError("image_url", "");
  }

  function updateCounter() {
    const n = cpLength(bioInput.value);
    bioCount.textContent = n + " / " + BIO_MAX;
    bioCount.classList.toggle("over", n > BIO_MAX);
  }

  /* ------------------------------------------------------- live preview */
  const live = {
    box: $("live-preview"), name: $("live-name"), bio: $("live-bio"),
    avatar: $("live-avatar"), thumb: $("thumb-img"),
  };
  let imgTimer;

  function updateLivePreview() {
    const n = nameInput.value.trim(), b = bioInput.value.trim();
    live.name.textContent = n || "Your name";
    live.bio.textContent = b || "Your bio will appear here as you type.";
    live.box.classList.toggle("is-placeholder", !n && !b);
  }
  function updateLiveImage() {
    const u = urlInput.value;
    setImage(live.avatar, u);
    setImage(live.thumb, u);
  }

  nameInput.addEventListener("input", () => { updateLivePreview(); hintName(); });
  bioInput.addEventListener("input", () => { updateCounter(); updateLivePreview(); hintBio(); });
  urlInput.addEventListener("input", () => {
    hintUrl();
    clearTimeout(imgTimer);
    imgTimer = setTimeout(updateLiveImage, 350);
  });

  /* ---------------------------------------------- build card from server */
  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text; // textContent only: never innerHTML
    return node;
  }

  function buildCard(profile) {
    const card = el("article", "pc-card");
    card.setAttribute("aria-label", "Profile card for " + profile.name);

    const banner = el("div", "pc-banner");
    banner.setAttribute("aria-hidden", "true");
    banner.append(el("span", "pc-circle pc-c1"), el("span", "pc-circle pc-c2"), el("span", "pc-circle pc-c3"));

    const avatarWrap = el("div", "pc-avatar");
    const img = document.createElement("img");
    img.alt = profile.name + " profile photo";
    img.referrerPolicy = "no-referrer";
    setImage(img, profile.image_url, () =>
      toast("Couldn't load that image, so a default avatar is shown.", "error"));
    avatarWrap.appendChild(img);

    const name = el("h3", "pc-name", profile.name);
    const bio = el("p", "pc-bio", profile.bio);
    const divider = el("div", "pc-divider");

    const brand = el("div", "pc-brand");
    brand.append(el("span", "pc-brand-mark", "P"), el("span", "", "ProfileCraft"));
    const tagline = el("p", "pc-tagline", "Your Identity. Your Story. Your Digital Card.");
    const footer = el("div", "pc-footer");
    footer.append(brand, tagline);

    card.append(banner, avatarWrap, name, bio, divider, footer);
    return card;
  }

  function showCard(profile) {
    const card = buildCard(profile);
    card.classList.add("enter");
    cardSlot.replaceChildren(card);
    cardActions.hidden = false;
  }

  function showEmptyCard() {
    const empty = el("div", "card-empty");
    empty.id = "card-empty";
    const p = el("p", "", "Your card will appear here after you click Generate Profile Card.");
    empty.appendChild(p);
    cardSlot.replaceChildren(empty);
    cardActions.hidden = true;
  }

  /* -------------------------------------------------------------- submit */
  function showServerError(message, field) {
    formError.textContent = message;
    formError.hidden = false;
    // restart shake animation
    formError.style.animation = "none";
    void formError.offsetWidth;
    formError.style.animation = "";
    if (field) setFieldError(field, message);
    const target = { name: nameInput, bio: bioInput, image_url: urlInput }[field];
    if (target) target.focus();
  }

  async function handleSubmit(e) {
    e.preventDefault();
    clearAllErrors();
    submitBtn.disabled = true;
    submitBtn.classList.add("is-loading");
    submitBtn.setAttribute("aria-busy", "true");
    submitBtn.querySelector(".btn-label").textContent = "Generating…";

    try {
      let res;
      try {
        res = await fetch("/profile", {
          method: "POST",
          headers: { "Content-Type": "application/json", Accept: "application/json" },
          body: JSON.stringify({
            name: nameInput.value,
            bio: bioInput.value,
            image_url: urlInput.value,
          }),
        });
      } catch (netErr) {
        showServerError("Couldn't reach the server. Check your connection and try again.");
        toast("Network error.", "error");
        return;
      }

      let body = null;
      try { body = await res.json(); } catch (_) { /* non-JSON response */ }

      if (res.status === 200 && body && body.success === true && body.profile) {
        // The card is built from the SERVER's response, never from the form fields.
        serverProfile = body.profile;
        showCard(serverProfile);
        toast(body.message || "Profile generated.", "success");
        $("result").scrollIntoView({ behavior: "smooth", block: "start" });
      } else {
        const msg = (body && body.message) || "Something went wrong (HTTP " + res.status + ").";
        showServerError(msg, body && body.field);
        toast(msg, "error");
      }
    } finally {
      submitBtn.disabled = false;
      submitBtn.classList.remove("is-loading");
      submitBtn.removeAttribute("aria-busy");
      submitBtn.querySelector(".btn-label").textContent = "Generate Profile Card";
    }
  }
  form.addEventListener("submit", handleSubmit);

  /* --------------------------------------------------------------- reset */
  resetBtn.addEventListener("click", () => {
    form.reset();
    clearAllErrors();
    updateCounter();
    updateLivePreview();
    updateLiveImage();
    serverProfile = null;
    showEmptyCard();
    nameInput.focus();
    toast("Form reset.", "success");
  });

  /* ---------------------------------------------------------------- copy */
  function profileText(p) {
    return "Name: " + p.name + "\nBio: " + p.bio + "\nImage: " + p.image_url;
  }
  copyBtn.addEventListener("click", () => {
    if (!serverProfile) return;
    const text = profileText(serverProfile);
    const fallback = () => {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      let done = false;
      try { done = document.execCommand("copy"); } catch (_) {}
      ta.remove();
      toast(done ? "Profile info copied." : "Copy failed.", done ? "success" : "error");
    };
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(() => toast("Profile info copied.", "success"), fallback);
    } else {
      fallback();
    }
  });

  /* -------------------------------------------------------- PNG download */
  function loadImage(src, cors) {
    return new Promise((resolve, reject) => {
      const img = new Image();
      if (cors) img.crossOrigin = "anonymous";
      img.referrerPolicy = "no-referrer";
      img.onload = () => resolve(img);
      img.onerror = () => reject(new Error("image failed"));
      img.src = src;
    });
  }

  function wrapLines(ctx, text, maxWidth) {
    const lines = [];
    text.split(/\r?\n/).forEach((para) => {
      if (!para.trim()) { lines.push(""); return; }
      let line = "";
      para.split(/\s+/).filter(Boolean).forEach((word) => {
        // break words that are wider than the line
        while (ctx.measureText(word).width > maxWidth) {
          let cut = 1;
          while (cut < word.length && ctx.measureText(word.slice(0, cut + 1)).width <= maxWidth) cut++;
          if (line) { lines.push(line); line = ""; }
          lines.push(word.slice(0, cut));
          word = word.slice(cut);
        }
        const test = line ? line + " " + word : word;
        if (ctx.measureText(test).width <= maxWidth) line = test;
        else { lines.push(line); line = word; }
      });
      lines.push(line);
    });
    return lines;
  }

  function roundRectPath(ctx, x, y, w, h, r) {
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r);
    ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
  }

  async function renderCardPng(profile) {
    // Cross-origin images only export if the host allows CORS; otherwise use the default avatar.
    let avatar, usedFallback = false;
    try {
      avatar = await loadImage(profile.image_url, true);
    } catch (_) {
      avatar = await loadImage(DEFAULT_AVATAR, false);
      usedFallback = true;
    }

    const S = 2, W = 600, PAD = 52, BANNER = 170, R = 78;
    const probe = document.createElement("canvas").getContext("2d");
    probe.font = "800 38px " + FONT;
    const nameLines = wrapLines(probe, profile.name, W - PAD * 2);
    probe.font = "400 23px " + FONT;
    const bioLines = wrapLines(probe, profile.bio, W - PAD * 2);

    const nameLH = 46, bioLH = 34;
    const nameTop = BANNER + R + 30;
    const bioTop = nameTop + nameLines.length * nameLH + 14;
    const H = bioTop + bioLines.length * bioLH + 120;

    const canvas = document.createElement("canvas");
    canvas.width = W * S;
    canvas.height = H * S;
    const ctx = canvas.getContext("2d");
    ctx.scale(S, S);

    // card body
    roundRectPath(ctx, 0, 0, W, H, 36);
    ctx.save();
    ctx.clip();
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, W, H);

    // banner
    const g = ctx.createLinearGradient(0, 0, W, BANNER);
    g.addColorStop(0, "#6c5ce7");
    g.addColorStop(1, "#4f7cff");
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, W, BANNER);
    ctx.fillStyle = "rgba(255,255,255,0.14)";
    ctx.beginPath(); ctx.arc(W - 40, 10, 100, 0, Math.PI * 2); ctx.fill();
    ctx.beginPath(); ctx.arc(70, BANNER - 10, 60, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = "rgba(255,255,255,0.2)";
    ctx.beginPath(); ctx.arc(150, 46, 26, 0, Math.PI * 2); ctx.fill();

    // avatar with white ring + shadow
    const cx = W / 2, cy = BANNER;
    ctx.save();
    ctx.shadowColor = "rgba(20,25,58,0.25)";
    ctx.shadowBlur = 24;
    ctx.shadowOffsetY = 8;
    ctx.fillStyle = "#fff";
    ctx.beginPath(); ctx.arc(cx, cy, R + 8, 0, Math.PI * 2); ctx.fill();
    ctx.restore();
    ctx.save();
    ctx.beginPath(); ctx.arc(cx, cy, R, 0, Math.PI * 2); ctx.clip();
    const iw = avatar.naturalWidth || R * 2, ih = avatar.naturalHeight || R * 2;
    const scale = Math.max((R * 2) / iw, (R * 2) / ih);
    ctx.drawImage(avatar, cx - (iw * scale) / 2, cy - (ih * scale) / 2, iw * scale, ih * scale);
    ctx.restore();

    // text
    ctx.textAlign = "center";
    ctx.textBaseline = "alphabetic";
    ctx.fillStyle = "#14193a";
    ctx.font = "800 38px " + FONT;
    nameLines.forEach((l, i) => ctx.fillText(l, cx, nameTop + 34 + i * nameLH - 8));
    ctx.fillStyle = "#5f6788";
    ctx.font = "400 23px " + FONT;
    bioLines.forEach((l, i) => ctx.fillText(l, cx, bioTop + 24 + i * bioLH));

    // divider + brand
    const divY = H - 84;
    const dg = ctx.createLinearGradient(PAD, 0, W - PAD, 0);
    dg.addColorStop(0, "rgba(217,211,245,0)");
    dg.addColorStop(0.5, "rgba(217,211,245,1)");
    dg.addColorStop(1, "rgba(217,211,245,0)");
    ctx.fillStyle = dg;
    ctx.fillRect(PAD, divY, W - PAD * 2, 1.5);

    ctx.font = "800 22px " + FONT;
    const brandW = ctx.measureText("ProfileCraft").width + 38;
    const bx = cx - brandW / 2, by = divY + 22;
    const bg = ctx.createLinearGradient(bx, by, bx + 28, by + 28);
    bg.addColorStop(0, "#6c5ce7");
    bg.addColorStop(1, "#4f7cff");
    ctx.fillStyle = bg;
    roundRectPath(ctx, bx, by, 28, 28, 9);
    ctx.fill();
    ctx.fillStyle = "#fff";
    ctx.font = "800 17px " + FONT;
    ctx.fillText("P", bx + 14, by + 20);
    ctx.fillStyle = "#14193a";
    ctx.font = "800 22px " + FONT;
    ctx.textAlign = "left";
    ctx.fillText("ProfileCraft", bx + 38, by + 22);
    ctx.textAlign = "center";
    ctx.fillStyle = "#8a90ad";
    ctx.font = "400 14px " + FONT;
    ctx.fillText("Your Identity. Your Story. Your Digital Card.", cx, by + 52);
    ctx.restore();

    const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/png"));
    return { blob, usedFallback };
  }

  downloadBtn.addEventListener("click", async () => {
    if (!serverProfile) return;
    downloadBtn.disabled = true;
    downloadBtn.classList.add("is-loading");
    try {
      const { blob, usedFallback } = await renderCardPng(serverProfile);
      if (!blob) throw new Error("export failed");
      const slug = serverProfile.name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 40) || "profile";
      const a = document.createElement("a");
      const url = URL.createObjectURL(blob);
      a.href = url;
      a.download = "profilecraft-" + slug + ".png";
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 2000);
      toast(
        usedFallback
          ? "Downloaded. The image host blocks exports, so a default avatar was used in the PNG."
          : "Profile card downloaded.",
        "success"
      );
    } catch (_) {
      toast("Couldn't create the PNG. Please try again.", "error");
    } finally {
      downloadBtn.disabled = false;
      downloadBtn.classList.remove("is-loading");
    }
  });

  /* --------------------------------------------------------------- theme */
  $("theme-toggle").addEventListener("click", () => {
    const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    try { localStorage.setItem("profilecraft-theme", next); } catch (_) {}
  });

  /* ---------------------------------------------------------------- init */
  updateCounter();
  updateLivePreview();
})();
