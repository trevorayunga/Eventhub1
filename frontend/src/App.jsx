import { useEffect, useState } from "react";
import { Link, Navigate, Route, Routes, useNavigate } from "react-router-dom";
import { api, save } from "./api";
import Auth from "./Auth";
import { Admin, EventForm, Organizer } from "./Dashboards";
import { Details, Home, Tickets } from "./Events";

const start = { user: "/", organizer: "/organizer", admin: "/admin" };
const links = { user: "My tickets", organizer: "My events", admin: "Approvals" };

export default function App() {
  const go = useNavigate();
  const [me, setMe] = useState(sessionStorage.getItem("access_token") ? undefined : null);

  const signOut = () => { sessionStorage.clear(); setMe(null); go("/login"); };
  useEffect(() => {
    if (me === undefined) api("/me").then(setMe, () => { sessionStorage.clear(); setMe(null); });
  }, []);
  const done = async (tokens) => {
    save(tokens);
    const user = await api("/me");
    setMe(user);
    go(start[user.role]);
  };
  if (me === undefined) return <p className="p-8">Loading...</p>;
  const only = (role, page) => (me?.role === role ? page : <Navigate to="/login" />);

  return (
    <>
      <nav className="flex flex-wrap items-center gap-4 bg-ink p-4 text-white">
        <Link to="/" className="mr-auto font-display text-2xl font-extrabold">EventHub</Link>
        <Link to="/">Events</Link>
        {me && <Link to={me.role === "user" ? "/tickets" : start[me.role]}>{links[me.role]}</Link>}
        {me ? <button onClick={signOut}>Sign out</button> : <Link to="/login">Sign in</Link>}
      </nav>
      <main className="mx-auto max-w-6xl p-4 md:p-8">
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/events/:id" element={<Details me={me} />} />
          <Route path="/login" element={<Auth key="in" onDone={done} />} />
          <Route path="/register" element={<Auth key="up" isNew onDone={done} />} />
          <Route path="/tickets" element={only("user", <Tickets />)} />
          <Route path="/organizer" element={only("organizer", <Organizer me={me} />)} />
          <Route path="/organizer/new" element={only("organizer", <EventForm />)} />
          <Route path="/organizer/edit/:id" element={only("organizer", <EventForm />)} />
          <Route path="/admin" element={only("admin", <Admin />)} />
          <Route path="*" element={<Navigate to="/" />} />
        </Routes>
      </main>
    </>
  );
}