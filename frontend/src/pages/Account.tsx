import { useState } from "react";
import { Link } from "react-router-dom";
import { Download } from "lucide-react";
import {
  api,
  client,
  useData,
  useApp,
  Head,
  Busy,
  Button,
  Badge,
  date,
  Empty,
  Avatar,
  Modal,
  Confirm,
  Select,
  useFilter,
  Pager,
  run,
  toast,
} from "../shared";
import { Field } from "./Auth";
export function Account({ password = false }) {
  const { u } = useApp();
  return (
    <>
      <Head title={password ? "Change Password" : "User Profile"} />
      <form
        className="card stack narrow"
        onSubmit={(e) => {
          e.preventDefault();
          const body = Object.fromEntries(new FormData(e.currentTarget));
          if (password) {
            if (body.confirm !== body.password)
              return toast.error("Passwords must match.");
            run(async () => {
              await api.post("/auth/password", {
                current: body.current,
                password: body.password,
              });
              client.clear();
              location.assign("/login");
            }, "Password updated");
          } else run(() => api.patch("/auth/me", body), "Profile updated");
        }}
      >
        {password ? (
          <>
            <Field
              type="password"
              label="Current password"
              name="current"
              required
            />
            <Field
              type="password"
              label="New password"
              name="password"
              minLength={10}
              maxLength={128}
              required
            />
            <Field
              type="password"
              label="Confirm password"
              name="confirm"
              required
            />
            <p>Use at least 10 characters. All sessions will end.</p>
          </>
        ) : (
          <>
            <div className="row">
              <Avatar user={u} />
              <Badge>{u.admin ? "Administrator" : "Regular user"}</Badge>
            </div>
            <Field
              name="name"
              label="Full name"
              defaultValue={u.name}
              required
            />
            <Field
              name="email"
              label="Email address"
              type="email"
              defaultValue={u.email}
              required
            />
            <p>
              Created {date(u.created)}
              <br />
              Last login {date(u.last_login, true)}
            </p>
            <Link to="/change-password">Change password</Link>
          </>
        )}
        <Button>Save changes</Button>
      </form>
    </>
  );
}
import { ProcessingSettings } from "./Processing";
import { MemorySettings } from "./MemoryPanels";
export function Preferences() {
  const { u, prefs, config } = useApp();
  return (
    <>
      <Head title="Settings">
        <a href="/ai-preferences">AI preferences & privacy</a>
        {u.admin && <a href="/language-models">Language Models</a>}
      </Head>
      <div className="two">
        <form
          className="card stack"
          onSubmit={(e) => {
            e.preventDefault();
            const data = new FormData(e.currentTarget);
            run(() =>
              api.put("/settings", {
                ...Object.fromEntries(data),
                notifications: data.has("notifications"),
              }),
            );
          }}
        >
          <h2>Workspace preferences</h2>
          {[
            ["theme", "Theme", ["light", "dark"]],
            ["view", "Default document view", ["list", "grid"]],
            ["date", "Date format", ["local", "long", "iso"]],
          ].map(([key, label, values]: any) => (
            <label key={key}>
              {label}
              <Select
                label={label}
                name={key}
                values={values}
                defaultValue={prefs[key]}
              />
            </label>
          ))}
          <label className="check">
            <input
              type="checkbox"
              name="notifications"
              defaultChecked={prefs.notifications}
            />
            In-app notifications
          </label>
          <Button>Save preferences</Button>
          <Link to="/profile">Account settings</Link>
        </form>
        {u.admin && (
          <form
            className="card stack"
            onSubmit={(e) => {
              e.preventDefault();
              const data = new FormData(e.currentTarget);
              run(() =>
                api.put("/settings/application", {
                  mb: Number(data.get("mb")),
                  registration: data.has("registration"),
                  types: data.getAll("types"),
                }),
              );
            }}
          >
            <h2>Application settings</h2>
            <label>
              Maximum upload size (MB)
              <input
                type="number"
                name="mb"
                required
                min={1}
                max={100}
                defaultValue={config.mb}
              />
            </label>
            <h3>Allowed file types</h3>
            {["pdf", "docx", "txt"].map((t) => (
              <label key={t} className="check">
                <input
                  name="types"
                  type="checkbox"
                  value={t}
                  defaultChecked={config.types.includes(t)}
                />
                {t.toUpperCase()}
              </label>
            ))}
            <label className="check">
              <input
                type="checkbox"
                defaultChecked={config.registration}
                name="registration"
              />
              Allow registration
            </label>
            <Button>Save application settings</Button>
          </form>
        )}
      </div>
      {u.admin && (
        <>
          <ProcessingSettings />
          <MemorySettings />
        </>
      )}
    </>
  );
}
export function People() {
  const f = useFilter(),
    users = useData("/users?" + f.query),
    d = users.data,
    { u } = useApp();
  const [selected, set] = useState<any>(),
    [action, ask] = useState<any>(),
    close = () => {
      set(null);
      ask(null);
    };
  return (
    <>
      <Head title="User Management" />
      {d && (
        <div className="three">
          {["Registered users", "Active users", "Inactive users"].map(
            (v, i) => (
              <div className="card" key={v}>
                <h1>{[d.total, d.active, d.total - d.active][i]}</h1>
                <p>{v}</p>
              </div>
            ),
          )}
        </div>
      )}
      <section className="card">
        <div className="filters">
          <input
            aria-label="Search users"
            placeholder="Search users"
            {...f.props("q")}
          />
          <Select
            label="Role"
            values={["admin", "user"]}
            all="All roles"
            {...f.props("role")}
          />
        </div>
        {!d ? (
          <Busy query={users} />
        ) : !d.items.length ? (
          <Empty>No matching users</Empty>
        ) : (
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Role</th>
                  <th>Status</th>
                  <th>Documents</th>
                  <th>Last login</th>
                </tr>
              </thead>
              <tbody>
                {d.items.map((r) => (
                  <tr key={r.id}>
                    <td>
                      <button className="link" onClick={() => set(r)}>
                        {r.name}
                      </button>
                      <small>{r.email}</small>
                    </td>
                    <td>{r.admin ? "Administrator" : "Regular user"}</td>
                    <td>
                      <Badge>{r.active ? "Active" : "Inactive"}</Badge>
                    </td>
                    <td>{r.count}</td>
                    <td>{date(r.last_login, true)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      {selected &&
        (action ? (
          <Confirm
            title={action.title + "?"}
            detail={selected.email + " will be signed out of all sessions."}
            close={close}
            action={() =>
              api.patch("/users/" + selected.id, {
                active: selected.active,
                admin: selected.admin,
                ...action.patch,
              })
            }
          />
        ) : (
          <Modal title={selected.name} close={close}>
            <div className="stack">
              <p>
                {selected.email} · Joined {date(selected.created)}
              </p>
              <p>
                {selected.count} documents · Last login{" "}
                {date(selected.last_login, true)}
              </p>
              {selected.id !== u.id ? (
                <>
                  {["active", "admin"].map((k, i) => {
                    const title = i
                      ? selected.admin
                        ? "Demote to regular user"
                        : "Promote to administrator"
                      : selected.active
                        ? "Deactivate account"
                        : "Activate account";
                    return (
                      <Button
                        key={k}
                        variant="outline"
                        onClick={() =>
                          ask({ title, patch: { [k]: !selected[k] } })
                        }
                      >
                        {title}
                      </Button>
                    );
                  })}
                </>
              ) : (
                <p>You cannot change your own access.</p>
              )}
            </div>
          </Modal>
        ))}
    </>
  );
}
export function Audit() {
  const { u } = useApp(),
    f = useFilter(),
    users = useData("/users", u.admin),
    path = "/audit-logs?" + f.query,
    query = useData(path),
    d = query.data;
  return (
    <>
      <Head title="Audit Logs" sub="Review account and resource activity.">
        <Button asChild variant="outline">
          <a href={"/api/v1" + path + "&export=true"}>
            <Download />
            Export CSV
          </a>
        </Button>
      </Head>
      <section className="card">
        <div className="filters">
          <input
            placeholder="Search activity"
            aria-label="Search activity"
            {...f.props("q")}
          />
          <Select
            label="Action"
            all="All actions"
            values={d?.actions || []}
            {...f.props("action")}
          />
          {u.admin && (
            <Select
              all="All users"
              label="User"
              values={users.data?.items || []}
              {...f.props("actor")}
            />
          )}
          <label>
            From
            <input type="date" {...f.props("start")} />
          </label>
          <label>
            To
            <input type="date" {...f.props("end")} />
          </label>
        </div>
        {!d ? (
          <Busy query={query} />
        ) : !d.items.length ? (
          <Empty>No matching events</Empty>
        ) : (
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  <th>Timestamp</th>
                  <th>User</th>
                  <th>Action</th>
                  <th>Resource</th>
                  <th>Outcome</th>
                  <th>Details</th>
                </tr>
              </thead>
              <tbody>
                {d.items.map((r) => (
                  <tr key={r.id}>
                    <td>{date(r.created, true)}</td>
                    <td>{r.by}</td>
                    <td>{r.action}</td>
                    <td>{r.resource}</td>
                    <td>
                      <Badge>{r.outcome}</Badge>
                    </td>
                    <td>
                      <details>
                        <summary>Event</summary>
                        <small>
                          Event ID {r.id}
                          <br />
                          User ID {r.actor}
                          <br />
                          Resource ID {r.target}
                        </small>
                      </details>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {d && <Pager total={d.total} f={f} />}
      </section>
    </>
  );
}
