import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "./api";
import { money, useLoad } from "./Events";

const card = "flex flex-wrap items-center justify-between gap-4 rounded-2xl bg-white p-5 shadow";

export function Organizer({ me }) {
  const { data, error, setError, load } = useLoad("/events");
  if (!me.approved) return <h1 className="text-3xl">Your account is waiting for admin approval</h1>;
  const remove = (id) => window.confirm("Delete this event?") &&
    api(`/events/${id}`, undefined, "DELETE").then(load, (e) => setError(e.message));
  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-4xl">My events</h1>
        <Link to="/organizer/new" className="rounded-full bg-flare px-5 py-2 font-semibold">Add event</Link>
      </div>
      <p role="alert">{error}</p>
      <ul className="mt-6 grid gap-4">
        {data?.filter((e) => e.owner_id === me.id).map((e) => (
          <li key={e.id} className={card}>
            <div>
              <h2 className="text-xl">{e.title}</h2>
              <p>{e.sold} sold, {e.remaining} left, {money(e.price)}</p>
            </div>
            <div className="flex items-center gap-3">
              <Link to={`/organizer/edit/${e.id}`} className="underline">Edit</Link>
              <button onClick={() => remove(e.id)}>Delete</button>
            </div>
          </li>
        ))}
      </ul>
    </>
  );
}

const fields = [["title", "Title"], ["category", "Category"], ["venue", "Venue"], ["city", "City"],
  ["starts_at", "Starts", "datetime-local"], ["ends_at", "Ends", "datetime-local"],
  ["price", "Price (KES)", "number"], ["capacity", "Capacity", "number"], ["image_url", "Image link (optional)", "url"]];

export function EventForm() {
  const { id } = useParams();
  const go = useNavigate();
  const [old, setOld] = useState(id ? null : {});
  const [error, setError] = useState("");
  useEffect(() => { if (id) api(`/events/${id}`).then(setOld, (e) => setError(e.message)); }, [id]);
  if (!old) return <p>{error || "Loading..."}</p>;

  const submit = (e) => {
    e.preventDefault();
    const v = Object.fromEntries(new FormData(e.target));
    const body = { ...v, price: Number(v.price), capacity: Number(v.capacity) };
    api(id ? `/events/${id}` : "/events", body, id ? "PUT" : "POST")
      .then(() => go("/organizer"), (x) => setError(x.message));
  };
  return (
    <form onSubmit={submit} className="mx-auto grid max-w-2xl gap-4 rounded-3xl bg-white p-6 shadow-xl sm:grid-cols-2">
      <h1 className="text-3xl sm:col-span-2">{id ? "Edit event" : "New event"}</h1>
      {fields.map(([name, label, type]) => (
        <label key={name}>{label}
          <input name={name} type={type} min={type === "number" ? (name === "price" ? 0 : 1) : undefined}
            required={name !== "image_url"}
            defaultValue={type === "datetime-local" ? old[name]?.slice(0, 16) : old[name]} />
        </label>
      ))}
      <label className="sm:col-span-2">Description
        <textarea name="description" minLength={10} required defaultValue={old.description} />
      </label>
      <p role="alert" className="text-red-700 sm:col-span-2">{error}</p>
      <button className="sm:col-span-2">Save event</button>
    </form>
  );
}

export function Admin() {
  const { data, error, setError, load } = useLoad("/admin/organizers");
  const decide = (id, action) =>
    api(`/admin/organizers/${id}/${action}`, {}).then(load, (e) => setError(e.message));
  return (
    <>
      <h1 className="text-4xl">Organizer requests</h1>
      <p role="alert">{error}</p>
      {data?.length === 0 && <p>No requests waiting.</p>}
      <ul className="mt-6 grid gap-4">
        {data?.map((u) => (
          <li key={u.id} className={card}>
            {u.email}
            <div className="flex gap-3">
              <button onClick={() => decide(u.id, "approve")}>Approve</button>
              <button onClick={() => decide(u.id, "reject")}>Reject</button>
            </div>
          </li>
        ))}
      </ul>
    </>
  );
}