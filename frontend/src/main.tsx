import { useState, useEffect, lazy, Suspense } from "react";
import { createRoot } from "react-dom/client";
import {
  BrowserRouter,
  Routes,
  Route,
  Link,
  NavLink,
  Navigate,
  useLocation,
  useNavigate,
} from "react-router-dom";
import { QueryClientProvider } from "@tanstack/react-query";
import { Toaster } from "sonner";
import {
  PanelLeft,
  LayoutDashboard,
  Files,
  CloudUpload,
  Database,
  Workflow,
  MessagesSquare,
  History,
  ScanLine,
  ShieldCheck,
  Activity,
  SearchCheck,
  ArchiveRestore,
  LockKeyhole,
  ChartColumn,
  ScrollText,
  Users,
  Settings,
  LogOut,
  Search,
  Bell,
  Sun,
  Moon,
  ChevronDown,
  ChevronRight,
  Check,
} from "lucide-react";
import {
  Context,
  api,
  client,
  Busy,
  useData,
  Avatar,
  Icon,
  run,
  Badge,
  date,
  Empty,
  Button,
} from "./shared";
import { Auth, Brand } from "./pages/Auth";
const Dashboard = lazy(() => import("./pages/Dashboard"));
import { Documents, Upload, Details, Sources } from "./pages/Library";
import { Account, Preferences, Audit, People } from "./pages/Account";
import "@fontsource-variable/inter";
import "./style.css";
const groups: any[] = [
  ["Overview", ["Dashboard", LayoutDashboard]],
  [
    "Knowledge management",
    ["Documents", Files],
    ["Upload Document", CloudUpload],
    ["Knowledge Sources", Database],
  ],
  [
    "AI Memory",
    [
      "Memory Explorer",
      Workflow,
      "Explore memory relationships in a knowledge graph.",
      "Graph navigation",
      "Source links",
      "Dependency mapping",
    ],
    [
      "AI Workspace",
      MessagesSquare,
      "Ask questions about approved knowledge.",
      "Conversational search",
      "Citations",
      "Source previews",
    ],
    [
      "Memory Timeline",
      History,
      "Follow how stored knowledge changes over time.",
      "Version history",
      "Change comparisons",
      "Update filters",
    ],
  ],
  [
    "Security",
    [
      "Security Scanner",
      ScanLine,
      "Inspect documents for suspicious content.",
      "Instruction inspection",
      "Prompt injection indicators",
      "Sensitive data checks",
    ],
    [
      "Memory Firewall",
      ShieldCheck,
      "Control which memories agents can retrieve for a given purpose.",
      "Access policies",
      "Purpose matching",
      "Retrieval logs",
    ],
    [
      "Drift Monitor",
      Activity,
      "Monitor unexpected changes in stored knowledge.",
      "Baselines",
      "Change tracking",
      "Drift alerts",
    ],
    [
      "Investigations",
      SearchCheck,
      "Trace the sources behind an AI response.",
      "Response history",
      "Influence analysis",
      "Evidence review",
    ],
    [
      "Quarantine",
      LockKeyhole,
      "Isolate suspicious knowledge for review.",
      "Document isolation",
      "Affected memories",
      "Release controls",
    ],
    [
      "Recovery Center",
      ArchiveRestore,
      "Restore affected memories selectively.",
      "Recovery points",
      "Reconstruction",
      "Dependency checks",
    ],
  ],
  [
    "Analytics",
    [
      "Security Reports",
      ChartColumn,
      "Review memory security and recovery outcomes.",
      "Findings",
      "Integrity trends",
      "Recovery summaries",
    ],
    ["Audit Logs", ScrollText],
  ],
  ["Administration", ["User Management", Users], ["Settings", Settings]],
];
const slug = (s: string) => "/" + s.toLowerCase().replaceAll(" ", "-");
const pages = groups.flatMap((g) => g.slice(1));
function Planned({ item }: any) {
  const [title, Glyph, desc, ...features] = item;
  return (
    <section className="card planned">
      <div className="diagram">
        <Files />
        <i />
        <Glyph />
        <i />
        <Database />
      </div>
      <Badge>Coming Soon</Badge>
      <h1>{title}</h1>
      <p>{desc}</p>
      <h3>Planned capabilities</h3>
      {features.map((f) => (
        <p key={f}>{f}</p>
      ))}
    </section>
  );
}
function Missing({ denied = false }) {
  return (
    <section className="planned card">
      <h1>{denied ? "Unauthorized access" : "Page not found"}</h1>
      <p>
        {denied
          ? "This page requires administrator privileges."
          : "This page does not exist."}
      </p>
      <Link to="/">Return to dashboard</Link>
    </section>
  );
}
function App() {
  const me = useData("/auth/me"),
    u = me.data,
    settings = useData("/settings", !!u),
    prefs = settings.data?.personal,
    notes = useData("/notifications", !!u);
  const { pathname: path, search } = useLocation(),
    go = useNavigate();
  const [small, setSmall] = useState(false),
    [mobile, setMobile] = useState(false),
    [menu, setMenu] = useState(""),
    [q, setQ] = useState("");
  useEffect(() => {
    setMenu("");
    setMobile(false);
    setQ("");
    window.scrollTo(0, 0);
  }, [path, search]);
  useEffect(() => {
    if (prefs) localStorage.theme = prefs.theme;
    document.documentElement.classList.toggle(
      "dark",
      localStorage.theme === "dark",
    );
  }, [prefs]);
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setMenu("");
        setMobile(false);
      }
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, []);
  if (me.isPending) return <Busy />;
  if (!u) {
    if (me.error?.["response"]?.status !== 401) return <Busy query={me} />;
    return (
      <Routes>
        <Route path="/login" element={<Auth key="login" />} />
        <Route path="/register" element={<Auth key="register" registering />} />
        <Route path="*" element={<Navigate to="/login" replace />} />
      </Routes>
    );
  }
  if (!prefs) return <Busy query={settings} />;
  const current = path.startsWith("/documents/")
    ? "Document details"
    : (pages.find((p) => slug(p[0]) === path)?.[0] ??
      ({
        "/profile": "User Profile",
        "/change-password": "Change Password",
        "/unauthorized": "Unauthorized access",
      }[path] ||
        "Page not found"));
  const toggle = (m) => setMenu(menu === m ? "" : m);
  const logout = async () => {
    try {
      await api.post("/auth/logout");
      client.clear();
      location.assign("/login");
    } catch {
      location.reload();
    }
  };
  return (
    <Context.Provider value={{ u, prefs, config: settings.data.app }}>
      <div
        className={
          "layout " + (small ? "compact " : "") + (mobile ? "opened" : "")
        }
      >
        {mobile && <div className="overlay" onClick={() => setMobile(false)} />}
        <aside>
          <Brand sidebar />
          <nav>
            {groups.map(([label, ...items]) => (
              <section key={label}>
                <h4>{label}</h4>
                {items
                  .filter(([n]) => u.admin || n !== "User Management")
                  .map(([n, Glyph]) => (
                    <NavLink
                      key={n}
                      title={n}
                      to={slug(n)}
                      onClick={() => setMobile(false)}
                    >
                      <Glyph />
                      <span>{n}</span>
                    </NavLink>
                  ))}
              </section>
            ))}
          </nav>
          <footer>
            <Link to="/profile" title="User Profile">
              <Avatar user={u} />
              <span>
                <b>{u.name}</b>
                <small>{u.admin ? "Administrator" : "Regular user"}</small>
              </span>
            </Link>
            <Icon label="Logout" onClick={logout}>
              <LogOut />
            </Icon>
          </footer>
        </aside>
        <div className="workspace">
          <header>
            <Icon
              label="Toggle sidebar"
              onClick={() =>
                window.innerWidth <= 980 ? setMobile(!mobile) : setSmall(!small)
              }
            >
              <PanelLeft />
            </Icon>
            <div className="crumb">
              <Link to="/">Home</Link>
              <ChevronRight />
              {current}
            </div>
            <form
              className="search"
              onSubmit={(e) => {
                e.preventDefault();
                go("/documents?q=" + encodeURIComponent(q));
              }}
            >
              <Search />
              <input
                value={q}
                onChange={(e) => setQ(e.target.value)}
                aria-label="Global document search"
                placeholder="Search documents…"
              />
            </form>
            <Icon
              label="Toggle theme"
              onClick={() =>
                run(
                  () =>
                    api.put("/settings", {
                      ...prefs,
                      theme: prefs.theme === "light" ? "dark" : "light",
                    }),
                  "Theme updated",
                )
              }
            >
              {prefs.theme === "light" ? <Moon /> : <Sun />}
            </Icon>
            <button
              aria-label="Notifications"
              className="bell"
              onClick={() => toggle("notes")}
            >
              <Bell />
              {notes.data?.some((n) => !n.read) && <i />}
            </button>
            <button
              aria-label="Account menu"
              className="row"
              onClick={() => toggle("user")}
            >
              <Avatar user={u} />
              <ChevronDown />
            </button>
            {menu && (
              <>
                <div className="dismiss" onClick={() => setMenu("")} />
                <div className="card popup">
                  {menu === "user" ? (
                    <>
                      <Link to="/profile">User Profile</Link>
                      <Link to="/settings">Settings</Link>
                      <button onClick={logout}>Logout</button>
                    </>
                  ) : (
                    <>
                      <div className="between">
                        <b>Notifications</b>
                        <Icon
                          label="Mark all read"
                          onClick={() =>
                            run(
                              () => api.post("/notifications/read"),
                              "Marked as read",
                            )
                          }
                        >
                          <Check />
                        </Icon>
                      </div>
                      {notes.data?.length ? (
                        notes.data.map((n) => (
                          <div key={n.id} className="line">
                            {!n.read && "• "}
                            {n.message}
                            <small>{date(n.created, true)}</small>
                          </div>
                        ))
                      ) : (
                        <Empty>No notifications yet</Empty>
                      )}
                    </>
                  )}
                </div>
              </>
            )}
          </header>
          <main>
            <Suspense fallback={<Busy />}>
              <Routes>
                {["/", "/login", "/register"].map((p) => (
                  <Route
                    key={p}
                    path={p}
                    element={<Navigate to="/dashboard" replace />}
                  />
                ))}
                <Route path="/dashboard" element={<Dashboard />} />
                <Route path="/documents" element={<Documents key={search} />} />
                <Route path="/documents/:id" element={<Details />} />
                <Route path="/upload-document" element={<Upload />} />
                <Route path="/knowledge-sources" element={<Sources />} />
                <Route path="/profile" element={<Account />} />
                <Route
                  path="/change-password"
                  element={<Account key="password" password />}
                />
                <Route
                  path="/settings"
                  element={<Preferences key={settings.dataUpdatedAt} />}
                />
                <Route path="/audit-logs" element={<Audit />} />
                <Route
                  path="/user-management"
                  element={
                    u.admin ? <People /> : <Navigate to="/unauthorized" />
                  }
                />
                <Route path="/unauthorized" element={<Missing denied />} />
                {pages
                  .filter((p) => p[2])
                  .map((p) => (
                    <Route
                      key={p[0]}
                      path={slug(p[0])}
                      element={<Planned item={p} />}
                    />
                  ))}
                <Route path="*" element={<Missing />} />
              </Routes>
            </Suspense>
          </main>
        </div>
      </div>
    </Context.Provider>
  );
}
createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={client}>
    <BrowserRouter>
      <App />
      <Toaster richColors />
    </BrowserRouter>
  </QueryClientProvider>,
);
