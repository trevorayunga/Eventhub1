import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "./api";
import { googleToken } from "./firebase";

export default function Auth({ isNew, onDone }) {
  const [role, setRole] = useState("user");
  const [error, setError] = useState("");
  const title = isNew ? "Create account" : "Sign in";
  const run = (request) => request.then(onDone).catch((e) => setError(e.message));

  const submit = (e) => {
    e.preventDefault();
    const values = Object.fromEntries(new FormData(e.target));
    run(api(isNew ? "/auth/register" : "/auth/login", { ...values, role }));
  };
  const google = () => run(googleToken().then((token) => api("/auth/firebase", { token, role })));

  return (
    <div className="grid overflow-hidden rounded-3xl bg-white shadow-xl md:grid-cols-2">
      <aside className="bg-linear-to-br from-violet-800 to-fuchsia-600 p-8 text-white md:p-12">
        <h2 className="text-4xl text-white">{isNew ? "Your next night out starts here" : "Welcome back"}</h2>
        <p className="mt-4">Find events, grab tickets or host your own.</p>
      </aside>
      <form onSubmit={submit} className="grid gap-4 p-8 md:p-12">
        <h1 className="text-3xl">{title}</h1>
        <fieldset className="grid grid-cols-2 gap-3">
          <legend className="mb-2">I am a</legend>
          {["user", "organizer"].map((r) => (
            <label key={r} className={`cursor-pointer rounded-xl border-2 p-3 text-center capitalize ${role === r ? "border-ink bg-violet-100 font-semibold" : "border-violet-200"}`}>
              <input type="radio" className="sr-only" checked={role === r} onChange={() => setRole(r)} />
              {r}
            </label>
          ))}
        </fieldset>
        {isNew && role === "organizer" && <p>An admin must approve you before you can publish events.</p>}
        <label>Email<input name="email" type="email" required /></label>
        <label>Password<input name="password" type="password" minLength={8} required /></label>
        <p role="alert" className="text-red-700">{error}</p>
        <button>{title}</button>
        <button type="button" onClick={google} className="border-2 border-ink bg-white">Continue with Google</button>
        <Link to={isNew ? "/login" : "/register"} className="text-center text-ink underline">
          {isNew ? "I have an account" : "Create an account"}
        </Link>
      </form>
    </div>
  );
}