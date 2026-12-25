import { useState } from "react";
import { Link } from "react-router-dom";
import {
  AreaChart,
  Area,
  CartesianGrid,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
} from "recharts";
import {
  Files,
  CloudUpload,
  Users,
  Clock,
  HardDrive,
  Database,
  ScrollText,
  ArrowUpRight,
} from "lucide-react";
import {
  useData,
  useApp,
  Head,
  Busy,
  Button,
  Badge,
  bytes,
  date,
  Empty,
} from "../shared";
const colors = ["#0d9488", "#2563eb", "#eaa033"];
export default function Dashboard() {
  const { u } = useApp(),
    [days, set] = useState(30),
    query = useData("/dashboard?days=" + days),
    d = query.data,
    health = useData("/health");
  return (
    <>
      <Head
        title={"Welcome back, " + u.name}
        sub="Manage your knowledge sources and AI memory security."
      >
        <Button asChild>
          <Link to="/upload-document">
            <CloudUpload />
            Upload Document
          </Link>
        </Button>
      </Head>
      <div className="between mb-4">
        <h2>{u.admin ? "Application overview" : "Your overview"}</h2>
        <select
          aria-label="Date range"
          value={days}
          onChange={(e) => set(+e.target.value)}
        >
          {[7, 30, 90].map((n) => (
            <option key={n} value={n}>
              Last {n} days
            </option>
          ))}
        </select>
      </div>
      {!d ? (
        <Busy query={query} />
      ) : (
        <>
          <div className="stats">
            {[Files, HardDrive, Clock, u.admin ? Users : CloudUpload].map(
              (Glyph, i) => (
                <div className="card" key={i}>
                  <div className="between">
                    <span className={"tile c" + i}>
                      <Glyph />
                    </span>
                    <strong>
                      {[d.total, bytes(d.size), d.pending, d.fourth][i]}
                    </strong>
                  </div>
                  <p>
                    {
                      [
                        "Total Documents",
                        "Total Storage Used",
                        "Pending Documents",
                        u.admin ? "Registered Users" : "Recent Uploads",
                      ][i]
                    }
                  </p>
                </div>
              ),
            )}
          </div>
          <div className="graphs">
            <div className="card">
              <h2>Document uploads</h2>
              {d.types.length ? (
                <ResponsiveContainer width="100%" height={200}>
                  <AreaChart data={d.timeline}>
                    <CartesianGrid vertical={false} strokeDasharray="3 4" />
                    <XAxis dataKey="label" minTickGap={20} />
                    <YAxis width={25} allowDecimals={false} />
                    <Tooltip />
                    <Area
                      isAnimationActive={false}
                      dot={{ r: 2 }}
                      dataKey="value"
                      name="Uploads"
                      stroke="#0d9488"
                      fill="#0d948825"
                      strokeWidth={2}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              ) : (
                <Empty>No uploads in this period</Empty>
              )}
            </div>
            {[d.types, d.statuses].map((rows, i) => (
              <div className="card" key={i}>
                <h2>{i ? "Review status" : "File types"}</h2>
                {rows.length ? (
                  <>
                    <ResponsiveContainer width="100%" height={138}>
                      <PieChart>
                        <Pie
                          isAnimationActive={false}
                          data={rows}
                          dataKey="value"
                          nameKey="label"
                          innerRadius={40}
                          outerRadius={63}
                        >
                          {rows.map((r, j) => (
                            <Cell key={r.label} fill={colors[j]} />
                          ))}
                        </Pie>
                        <Tooltip />
                      </PieChart>
                    </ResponsiveContainer>
                    <div className="row justify-center flex-wrap">
                      {rows.map((r, j) => (
                        <small key={r.label}>
                          <b style={{ color: colors[j] }}>●</b>{" "}
                          {r.label.toUpperCase()} {r.value}
                        </small>
                      ))}
                    </div>
                  </>
                ) : (
                  <Empty>No documents in this period</Empty>
                )}
              </div>
            ))}
          </div>
          <div className="two">
            <section className="card">
              <div className="between">
                <h2>Recent documents</h2>
                <Link to="/documents">View all</Link>
              </div>
              {d.documents.length ? (
                d.documents.map((r) => (
                  <div key={r.id} className="between line">
                    <Link to={"/documents/" + r.id}>{r.title}</Link>
                    <Badge>{r.status}</Badge>
                  </div>
                ))
              ) : (
                <Empty>Upload your first document to get started.</Empty>
              )}
            </section>
            <section className="card">
              <div className="between">
                <h2>Recent activity</h2>
                <Link to="/audit-logs">Audit logs</Link>
              </div>
              {d.activity.map((r) => (
                <div key={r.id} className="between line">
                  {r.action}
                  <small>
                    {r.by} · {date(r.created, true)}
                  </small>
                </div>
              ))}
            </section>
          </div>
          <div className="three">
            <section className="card">
              <h2>Quick actions</h2>
              {[CloudUpload, Files, Database, ScrollText].map((Glyph, i) => (
                <Link
                  className="row line"
                  key={i}
                  to={
                    [
                      "/upload-document",
                      "/documents",
                      "/knowledge-sources",
                      "/audit-logs",
                    ][i]
                  }
                >
                  <Glyph />
                  {
                    [
                      "Upload Document",
                      "View Documents",
                      "Browse Knowledge Sources",
                      "View Audit Logs",
                    ][i]
                  }
                  <ArrowUpRight className="ml-auto" />
                </Link>
              ))}
            </section>
            <section className="card">
              <h2>Storage overview</h2>
              {d.storage.length ? (
                d.storage.map((r) => (
                  <div key={r.label} className="line between">
                    {r.label.toUpperCase()}
                    <b>{bytes(r.value)}</b>
                  </div>
                ))
              ) : (
                <Empty>No storage used</Empty>
              )}
            </section>
            <section className="card">
              <h2>Service status</h2>
              {["api", "database", "storage"].map((k, i) => (
                <div key={k} className="line between">
                  {["Application API", "PostgreSQL", "File storage"][i]}
                  <Badge>
                    {health.data?.[k]
                      ? "Online"
                      : health.isPending
                        ? "Checking"
                        : "Unavailable"}
                  </Badge>
                </div>
              ))}
            </section>
          </div>
        </>
      )}
    </>
  );
}
