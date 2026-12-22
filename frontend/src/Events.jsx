import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "./api";

export function useLoad(path) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const load = () => api(path).then(setData, (e) => setError(e.message));
  useEffect(() => { load(); }, [path]);
  return { data, error, setError, load };
}

export const money = (n) => (n ? `KES ${n.toLocaleString()}` : "Free");
const when = (d) => new Date(d).toLocaleString([], { dateStyle: "medium", timeStyle: "short" });

function Cover({ event }) {
  return event.image_url
    ? <img src={event.image_url} alt="" className="h-44 w-full object-cover" />
    : <div className="h-44 bg-linear-to-br from-violet-600 via-fuchsia-500 to-amber-400" />;
}

export function Home() {
  const { data, error } = useLoad("/events");
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("All");
  const categories = ["All", ...new Set((data ?? []).map((e) => e.category))];
  const shown = (data ?? []).filter((e) =>
    (category === "All" || e.category === category) &&
    `${e.title} ${e.city} ${e.category}`.toLowerCase().includes(query.toLowerCase()));
  return (
    <>
      <section className="rounded-3xl bg-linear-to-r from-violet-800 to-fuchsia-600 p-8 md:p-14">
        <h1 className="text-4xl text-white md:text-6xl">Find your next event</h1>
        <input aria-label="Search events" placeholder="Search by title, city or category" className="mt-6 max-w-md" value={query} onChange={(e) => setQuery(e.target.value)} />
      </section>
         <div className="mt-6 flex flex-wrap gap-2">
        {categories.map((c) => (
          <button key={c} aria-pressed={c === category} onClick={() => setCategory(c)}
            className={c === category ? "bg-ink text-white hover:bg-violet-900" : "bg-white"}>
            {c}
          </button>
        ))}
      </div>
      <p role="alert">{error}</p>
      <ul className="mt-8 grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
        {shown.map((e) => (
          <li key={e.id} className="overflow-hidden rounded-2xl bg-white shadow-lg">
            <Cover event={e} />
            <div className="grid gap-1 p-4">
              <p className="text-fuchsia-700">{e.category}</p>
              <h2 className="text-xl"><Link to={`/events/${e.id}`}>{e.title}</Link></h2>
              <p>{e.venue}, {e.city}</p>
              <p>{when(e.starts_at)}</p>
              <p className="flex justify-between font-semibold">
                <span>{money(e.price)}</span>
                <span>{e.remaining ? `${e.remaining} left` : "Sold out"}</span>
              </p>
            </div>
          </li>
        ))}
      </ul>
    </>
  );
}

export function Details({ me }) {
  const { id } = useParams();
  const { data: e, error, setError, load } = useLoad(`/events/${id}`);
  const go = useNavigate();
  if (!e) return <p>{error || "Loading..."}</p>;
  const buy = () => {
    if (!me) return go("/login");
    api(`/events/${id}/tickets`, {}).then(() => go("/tickets"), (x) => { setError(x.message); load(); });
  };
  return (
    <article className="overflow-hidden rounded-3xl bg-white shadow-xl">
      <Cover event={e} />
      <div className="grid gap-3 p-6 md:p-10">
        <h1 className="text-4xl">{e.title}</h1>
        <p>{e.description}</p>
        <p>Venue: {e.venue}, {e.city}</p>
        <p>Starts: {when(e.starts_at)}</p>
        <p>Ends: {when(e.ends_at)}</p>
        <p className="text-2xl font-semibold">{money(e.price)}</p>
        <p>{e.remaining} of {e.capacity} tickets remaining</p>
        <p role="alert" className="text-red-700">{error}</p>
        {(!me || me.role === "user") && e.remaining > 0 && <button onClick={buy}>Buy ticket</button>}
      </div>
    </article>
  );
}

export function Tickets() {
  const { data, error, setError, load } = useLoad("/tickets");
  const cancel = (code) => window.confirm("Cancel this ticket?") &&
    api(`/tickets/${code}`, undefined, "DELETE").then(load, (e) => setError(e.message));
  return (
    <>
      <h1 className="text-4xl">My tickets</h1>
      <p role="alert">{error}</p>
      {data?.length === 0 && <p><Link to="/" className="underline">Find an event</Link> to get your first ticket.</p>}
      <ul className="mt-6 grid gap-4">
        {data?.map((t) => (
          <li key={t.code} className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border-l-8 border-ink bg-white p-5 shadow">
            <div>
              <h2 className="text-xl">{t.event.title}</h2>
              <p>{t.event.venue}, {when(t.event.starts_at)}</p>
              <p>{money(t.price_paid)}, code <code>{t.code}</code></p>
            </div>
            <button onClick={() => cancel(t.code)}>Cancel ticket</button>
          </li>
        ))}
      </ul>
    </>
  );
}