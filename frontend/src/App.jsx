import { useEffect, useState } from "react";
import { getJSON, request, store } from "./api.js";
import NewAnalysis from "./pages/NewAnalysis.jsx";
import JobPage from "./pages/JobPage.jsx";
import History from "./pages/History.jsx";
import Login from "./pages/Login.jsx";
import Admin from "./pages/Admin.jsx";
import About from "./pages/About.jsx";

// Very small hash router: #/new, #/job/12, #/history, #/login, #/admin, #/about
function useRoute() {
  const read = () => (window.location.hash.replace(/^#\/?/, "") || "new").split("/");
  const [route, setRoute] = useState(read);
  useEffect(() => {
    const update = () => setRoute(read());
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, []);
  return route;
}

export const go = (path) => { window.location.hash = "/" + path; };

export default function App() {
  const [page, param] = useRoute();
  const [info, setInfo] = useState(null);
  const [user, setUser] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    getJSON("/info").then(setInfo).catch((e) => setError(e.message));
    if (store.token) getJSON("/auth/me").then(setUser).catch(() => { store.token = ""; });
  }, []);

  const logout = async () => {
    await request("/auth/logout", { method: "POST" }).catch(() => {});
    store.token = "";
    setUser(null);
    go("new");
  };

  const link = (path, label) => (
    <a href={"#/" + path} className={page === path ? "active" : ""}>{label}</a>
  );

  if (error) return <div className="boot"><h2>Cannot reach the ResistoScan server</h2><p>{error}</p></div>;
  if (!info) return <div className="boot">Loading ResistoScan…</div>;

  return (
    <div className="shell">
      <header className="topbar">
        <a className="brand" href="#/new">
          <img src="/favicon.svg" alt="" /> ResistoScan
        </a>
        <nav>
          {link("new", "New analysis")}
          {link("history", "History")}
          {user?.role === "admin" && link("admin", "Admin")}
          {link("about", "How it works")}
        </nav>
        <div className="account">
          {user ? (
            <>
              <span className="muted">{user.email}</span>
              <button className="ghost" onClick={logout}>Log out</button>
            </>
          ) : (
            <a className="button ghost" href="#/login">Log in</a>
          )}
        </div>
      </header>

      <main>
        {page === "new" && <NewAnalysis info={info} user={user} />}
        {page === "job" && <JobPage key={param} id={Number(param)} />}
        {page === "history" && <History user={user} />}
        {page === "login" && <Login onLogin={(u) => { setUser(u); go("history"); }} />}
        {page === "admin" && <Admin user={user} />}
        {page === "about" && <About info={info} />}
      </main>

      <footer>
        <span>CARD {info.card_version} · model built {info.model_built} · engines: {info.engines.join(" + ")}</span>
        <span>{info.credit}</span>
        <strong>{info.disclaimer}</strong>
      </footer>
    </div>
  );
}
