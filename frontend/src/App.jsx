import React, { useCallback, useEffect, useState } from "react";
import { io } from "socket.io-client";

const api = async (path, { method = "GET", body, token } = {}) => {
  const res = await fetch(`/api${path}`, {
    method,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`);
  return data;
};

function AuthForm({ onAuth }) {
  const [mode, setMode] = useState("login");
  const [form, setForm] = useState({ username: "", email: "", password: "" });
  const [error, setError] = useState("");
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    try {
      const data = await api(mode === "login" ? "/login" : "/register", {
        method: "POST",
        body: form,
      });
      onAuth(data);
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <form className="card auth" onSubmit={submit}>
      <h2>{mode === "login" ? "Sign in" : "Create account"}</h2>
      {mode === "register" && (
        <input placeholder="Username" value={form.username} onChange={set("username")} required />
      )}
      <input type="email" placeholder="Email" value={form.email} onChange={set("email")} required />
      <input type="password" placeholder="Password (min 6)" value={form.password} onChange={set("password")} required />
      {error && <p className="error">{error}</p>}
      <button type="submit">{mode === "login" ? "Sign in" : "Register"}</button>
      <p className="muted link" onClick={() => setMode(mode === "login" ? "register" : "login")}>
        {mode === "login" ? "No account? Register" : "Have an account? Sign in"}
      </p>
      {mode === "register" && <p className="muted">The first account created becomes the admin.</p>}
    </form>
  );
}

function CreatePoll({ token, onCreated }) {
  const [question, setQuestion] = useState("");
  const [options, setOptions] = useState(["", ""]);
  const [error, setError] = useState("");

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    try {
      await api("/polls", { method: "POST", token, body: { question, options } });
      setQuestion("");
      setOptions(["", ""]);
      onCreated();
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <form className="card" onSubmit={submit}>
      <h3>Create a poll</h3>
      <input placeholder="Question" value={question} onChange={(e) => setQuestion(e.target.value)} required />
      {options.map((o, i) => (
        <input
          key={i}
          placeholder={`Option ${i + 1}`}
          value={o}
          onChange={(e) => setOptions(options.map((x, j) => (j === i ? e.target.value : x)))}
        />
      ))}
      <div className="row">
        {options.length < 10 && (
          <button type="button" className="secondary" onClick={() => setOptions([...options, ""])}>
            + Option
          </button>
        )}
        <button type="submit">Publish</button>
      </div>
      {error && <p className="error">{error}</p>}
    </form>
  );
}

function PollCard({ poll, user, token, onChange }) {
  const [error, setError] = useState("");
  const { results } = poll;
  const voted = poll.my_vote !== null;

  const vote = async (optionId) => {
    setError("");
    try {
      await api(`/polls/${poll.id}/vote`, { method: "POST", token, body: { option_id: optionId } });
      onChange();
    } catch (err) {
      setError(err.message);
    }
  };
  const adminAction = async (method, path) => {
    try {
      await api(path, { method, token });
      onChange();
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div className="card">
      <div className="row space">
        <h3>{poll.question}</h3>
        {!poll.is_active && <span className="badge">Closed</span>}
      </div>
      {results.options.map((o) => (
        <div key={o.id} className="option">
          <div className="row space">
            <span>
              {o.text} {poll.my_vote === o.id && "✓"}
            </span>
            <span className="muted">
              {o.percent}% ({o.votes})
            </span>
          </div>
          <div className="bar">
            <div className="fill" style={{ width: `${o.percent}%` }} />
          </div>
          {!voted && poll.is_active && (
            <button className="small" onClick={() => vote(o.id)}>
              Vote
            </button>
          )}
        </div>
      ))}
      <p className="muted">{results.total_votes} total votes {voted && "· you voted"}</p>
      {error && <p className="error">{error}</p>}
      {user.is_admin && (
        <div className="row">
          {poll.is_active && (
            <button className="secondary small" onClick={() => adminAction("POST", `/polls/${poll.id}/close`)}>
              Close
            </button>
          )}
          <button className="danger small" onClick={() => adminAction("DELETE", `/polls/${poll.id}`)}>
            Delete
          </button>
        </div>
      )}
    </div>
  );
}

function AdminStats({ token, refreshKey }) {
  const [s, setS] = useState(null);
  useEffect(() => {
    api("/admin/stats", { token }).then(setS).catch(() => {});
  }, [token, refreshKey]);
  if (!s) return null;
  return (
    <div className="stats">
      {Object.entries(s).map(([k, v]) => (
        <div key={k} className="card stat">
          <strong>{v}</strong>
          <span className="muted">{k.replace("_", " ")}</span>
        </div>
      ))}
    </div>
  );
}

export default function App() {
  const [session, setSession] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem("voteflow") || "null");
    } catch {
      return null;
    }
  });
  const [polls, setPolls] = useState([]);
  const [tick, setTick] = useState(0);

  const token = session?.token;
  const load = useCallback(async () => {
    if (!token) return;
    try {
      setPolls(await api("/polls", { token }));
      setTick((t) => t + 1);
    } catch {
      localStorage.removeItem("voteflow");
      setSession(null);
    }
  }, [token]);

  useEffect(() => {
    load();
  }, [load]);

  // Real-time: any vote or new poll triggers a refresh for all connected users.
  useEffect(() => {
    if (!token) return;
    const socket = io();
    socket.on("results_summary", load);
    socket.on("poll_created", load);
    return () => socket.disconnect();
  }, [token, load]);

  const onAuth = (data) => {
    localStorage.setItem("voteflow", JSON.stringify(data));
    setSession(data);
  };
  const logout = () => {
    localStorage.removeItem("voteflow");
    setSession(null);
    setPolls([]);
  };

  return (
    <div className="container">
      <header className="row space">
        <h1>VoteFlow v2</h1>
        {session && (
          <div className="row">
            <span className="muted">
              {session.user.username}
              {session.user.is_admin && " (admin)"}
            </span>
            <button className="secondary small" onClick={logout}>
              Log out
            </button>
          </div>
        )}
      </header>
      {!session ? (
        <AuthForm onAuth={onAuth} />
      ) : (
        <>
          {session.user.is_admin && <AdminStats token={token} refreshKey={tick} />}
          <CreatePoll token={token} onCreated={load} />
          {polls.length === 0 && <p className="muted">No polls yet. Create the first one!</p>}
          {polls.map((p) => (
            <PollCard key={p.id} poll={p} user={session.user} token={token} onChange={load} />
          ))}
        </>
      )}
    </div>
  );
}
