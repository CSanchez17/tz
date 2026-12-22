import { useCallback, useEffect, useState } from "react";
import { admin, type AdminUser } from "../api";

const PLANS = [
  ["free", "Free"],
  ["pro", "Pro"],
  ["premium", "Premium"],
] as const;

const day = (iso: string | null) => (iso ? new Date(iso).toLocaleDateString() : "–");

/** Admins only: every account with its plan; change a plan by hand (beta users) or disable an account. */
export default function AdminUsers({ me }: { me: string }) {
  const [users, setUsers] = useState<AdminUser[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    admin
      .users()
      .then(setUsers)
      .catch((e: Error) => setError(e.message));
  }, []);
  useEffect(load, [load]);

  const change = async (u: AdminUser, update: { plan?: string; disabled?: boolean }) => {
    setError(null);
    try {
      const row = await admin.update(u.id, update);
      setUsers((list) => list?.map((x) => (x.id === row.id ? row : x)) ?? null);
    } catch (e) {
      setError((e as Error).message);
    }
  };

  return (
    <main className="admin-users">
      <div className="card">
        <div className="card-title">
          <h2>Users</h2>
          <span className="chip">{users?.length ?? "…"}</span>
        </div>
        {error && (
          <p className="form-error" role="alert">
            {error}
          </p>
        )}
        <div className="table-wrap">
          <table className="table" aria-label="Users">
            <thead>
              <tr>
                <th>Email</th>
                <th>Plan</th>
                <th>Symbols</th>
                <th>Confirmed</th>
                <th>Joined</th>
                <th>Last sign-in</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {users?.map((u) => (
                <tr key={u.id} data-testid={`user-${u.email}`}>
                  <td>
                    {u.email} {u.role === "admin" && <span className="chip">admin</span>}
                  </td>
                  <td>
                    <select
                      value={u.plan}
                      onChange={(e) => change(u, { plan: e.target.value })}
                      aria-label={`Plan of ${u.email}`}
                    >
                      {PLANS.map(([id, label]) => (
                        <option key={id} value={id}>
                          {label}
                        </option>
                      ))}
                    </select>
                  </td>
                  <td className="num">{u.symbols}</td>
                  <td>{u.verified ? "yes" : "no"}</td>
                  <td>{day(u.created_at)}</td>
                  <td>{day(u.last_login_at)}</td>
                  <td>
                    {u.email === me ? (
                      <span className="muted">you</span>
                    ) : (
                      <button onClick={() => change(u, { disabled: !u.disabled })}>
                        {u.disabled ? "Enable" : "Disable"}
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </main>
  );
}
