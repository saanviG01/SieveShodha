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
import { Queue, Versions } from "./pages/Processing";
import Compare from "./pages/Compare";
import { Documents, Upload, Details, Sources } from "./pages/Library";
import { Account, Preferences, Audit, People } from "./pages/Account";
import "@fontsource-variable/inter";
import "./style.css";
const Dependencies = lazy(() => import("./pages/Dependencies"));
const MemoryPage = lazy(() => import("./pages/Memory"));
const AI = lazy(() => import("./pages/AI"));
const groups: any[] = [
  ["Overview", ["Dashboard", LayoutDashboard]],
  [
    "Knowledge management",
    ["Documents", Files],
    ["Upload Document", CloudUpload],
    ["Knowledge Sources", Database],
    ["Processing Queue", Activity],
    ["Document Versions", History],
    ["Provenance Explorer", Workflow],
    ["Integrity Monitor", ShieldCheck],
  ],
  [
    "AI Workspace",
    ["AI Assistant", MessagesSquare],
    ["Conversations", History],
    ["Response History", ScrollText],
  ],
  [
    "AI Memory",
    ["Memory Library", Database],
    ["Semantic Search", Search],
    ["Memory Explorer", Workflow],
    ["Embedding Jobs", Activity],

    ["Memory Timeline", History],
    ["Memory Dependencies", Workflow],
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
    ["AI Usage", ChartColumn],
    ["Retrieval Logs", ScrollText],
    ["Audit Logs", ScrollText],
  ],
  [
    "Administration",
    ["User Management", Users],
    ["Language Models", MessagesSquare],
    ["Embedding Models", Settings],
    ["Settings", Settings],
  ],
];
import { Firewall } from "./pages/Firewall";
import { Scanner } from "./pages/Scanner";
const slug = (s: string) =>
  s === "AI Assistant"
    ? "/ai-workspace"
    : "/" + s.toLowerCase().replaceAll(" ", "-");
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
    notes = useData("/notifications", !!u, 10000);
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
  const current = path.startsWith("/memory-dependencies") ? "Memory Dependencies" : path.startsWith("/memory-firewall")
    ? "Memory Firewall"
    : path.startsWith("/security-scanner")
      ? "Security Scanner"
      : path.startsWith("/memories/")
        ? "Memory details"
        : path.startsWith("/documents/")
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
                  .filter(
                    ([n]) =>
                      u.admin ||
                      ![
                        "User Management",
                        "Embedding Models",
                        "Language Models",
                      ].includes(n),
                  )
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
                            <div className="tools">
                              {n.document && (
                                <Link to={"/documents/" + n.document}>
                                  Document
                                </Link>
                              )}
                              {n.job && (
                                <Link to={"/processing-queue?job=" + n.job}>
                                  Job
                                </Link>
                              )}
                              {!n.read && (
                                <button
                                  onClick={() =>
                                    run(
                                      () =>
                                        api.post(
                                          "/notifications/" + n.id + "/read",
                                        ),
                                      "Marked as read",
                                    )
                                  }
                                >
                                  Mark read
                                </button>
                              )}
                            </div>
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
                {[
                  "memory-library",
                  "memories/:id",
                  "memory-explorer",
                  "semantic-search",
                  "embedding-jobs",
                  "memory-timeline",
                  "embedding-models",
                  "retrieval-logs",
                ].map((route) => (
                  <Route
                    key={route}
                    path={"/" + route}
                    element={
                      route === "embedding-models" && !u.admin ? (
                        <Navigate to="/unauthorized" />
                      ) : (
                        <MemoryPage key={path + search} />
                      )
                    }
                  />
                ))}
                {[
                  "ai-workspace",
                  "conversations",
                  "response-history",
                  "ai-usage",
                  "language-models",
                  "ai-preferences",
                ].map((route) => (
                  <Route
                    key={route}
                    path={"/" + route}
                    element={
                      route === "language-models" && !u.admin ? (
                        <Navigate to="/unauthorized" />
                      ) : (
                        <AI key={path} />
                      )
                    }
                  />
                ))}
                <Route
                  path="/security-scanner/*"
                  element={<Scanner key={path + search} />}
                />
                <Route
                  path="/memory-firewall/*"
                  element={<Firewall key={path + search} />}
                />
                <Route path="/memory-dependencies/*" element={<Suspense fallback={<p>Loading dependencies…</p>}><Dependencies key={path+search}/></Suspense>} />
                <Route path="/dashboard" element={<Dashboard />} />
                <Route path="/documents" element={<Documents key={search} />} />
                <Route path="/documents/:id" element={<Details key={path} />} />
                <Route path="/documents/:id/compare" element={<Compare />} />
                <Route
                  path="/processing-queue"
                  element={<Queue key={search} />}
                />
                {[
                  "Document Versions",
                  "Provenance Explorer",
                  "Integrity Monitor",
                ].map((mode) => (
                  <Route
                    key={mode}
                    path={slug(mode)}
                    element={<Versions key={mode} mode={mode} />}
                  />
                ))}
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
                  .filter(
                    (p) =>
                      p[2] &&
                      !["Security Scanner", "Memory Firewall"].includes(p[0]),
                  )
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
import "./memory.css";
