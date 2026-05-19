async function redirectIfSignedIn() {
  if (!appState.token) return;
  try {
    await api("/auth/me");
    window.location.replace("/dashboard");
  } catch {
    clearSession();
  }
}

$("#loginForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const status = $("#loginStatus");
  status.textContent = "Signing in...";
  try {
    const data = await api("/auth/login", {
      method: "POST",
      body: formPayload(event.currentTarget),
    });
    saveSession(data.access_token, data.user);
    status.textContent = "Signed in. Opening dashboard...";
    window.location.href = "/dashboard";
  } catch (error) {
    status.textContent = error.message;
    toast(error.message);
  }
});

redirectIfSignedIn();
