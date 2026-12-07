<#macro icon name>
  <#local paths = {
    "emblem":"M2 20 9.5 4H13l-7.5 16z M10 20l5.5-12 2 4.5-3.5 7.5z M19 15l2.5 5h-5z",
    "host":"M3 4h18v13H3z M8 21h8m-4-4v4",
    "user":"M16 8a4 4 0 1 1-8 0 4 4 0 0 1 8 0 M4 21v-2a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v2",
    "lock":"M5 10h14v11H5z M8 10V7a4 4 0 0 1 8 0v3 M12 14v3",
    "eye":"M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0",
    "arrow":"M4 12h15m-6-6 6 6-6 6"
  }>
  <svg aria-hidden="true" focusable="false" class="icon" viewBox="0 0 24 24" fill="${(name == 'emblem')?then('currentColor','none')}" stroke="currentColor" stroke-width="${(name == 'emblem')?then('0.6','1.65')}" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[name]}"/></svg>
</#macro>
<#assign brand=properties.brand hermes=(brand == "Hermes")>
<!doctype html>
<html lang="ro">
<head>
  <meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="light">
  <title>${brand} · ${hermes?then("Colectare","Analiză")}</title>
  <link rel="icon" href="${url.resourcesPath}/emblem.svg">
  <link rel="stylesheet" href="${url.resourcesPath}/theme.css">
  <script defer src="${url.resourcesPath}/login.js"></script>
</head>
<body>
<main class="login ${brand?lower_case}">
  <header class="masthead">
    <div class="suite"><span class="suite-mark"><@icon name="emblem"/></span>Hermes <i>/</i> Athena</div>
    <span class="host"><@icon name="host"/>${brand?lower_case}.localhost</span>
  </header>
  <div class="login-layout">
    <section class="cover" aria-label="${brand}">
      <img class="cover-portrait" src="${url.resourcesPath}/portrait.webp" alt="">
      <span class="cover-label"><i></i>${hermes?then("Colectare și transfer","Analiză și dovezi")}</span>
      <div class="cover-copy">
        <div class="display-name">${brand}</div>
        <p>${hermes?then("Colectează articole din sursele tale și pregătește pachete semnate pentru transfer.","Explorează relațiile dintre entități și verifică afirmațiile pe baza dovezilor.")}</p>
      </div>
    </section>
    <section class="login-card">
      <div class="login-inner">
        <div class="overline"><span></span>Acces operator</div>
        <h1>Autentificare</h1>
        <p class="login-intro">Introdu datele contului tău <span>${brand}</span>.</p>
        <form action="${url.loginAction}" method="post">
          <label class="field">Utilizator<span class="input-wrap"><@icon name="user"/><input required name="username" value="${(login.username)!''}" placeholder="Nume de utilizator" autocomplete="username" maxlength="120"></span></label>
          <div class="field"><label for="login-password">Parolă</label>
            <div class="input-wrap"><@icon name="lock"/><input id="login-password" required type="password" name="password" placeholder="Introdu parola" autocomplete="current-password" maxlength="1024"><button class="eye-button" type="button" aria-label="Afișează parola"><@icon name="eye"/></button></div>
          </div>
          <#if message?has_content><p role="alert" class="notice error"><#if messagesPerField.existsError('username','password')>Nume de utilizator sau parolă incorectă.<#else>${message.summary}</#if></p></#if>
          <button type="submit" class="enter"><span>Intră în aplicație</span><@icon name="arrow"/></button>
        </form>
      </div>
    </section>
  </div>
</main>
</body>
</html>
