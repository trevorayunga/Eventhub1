import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { MemoryRouter } from "react-router-dom";
import { afterAll, afterEach, beforeAll, expect, test, vi } from "vitest";
import App from "./App";
import { googleToken } from "./firebase";
import { handlers, organizer, user } from "./mocks";

vi.mock("./firebase", () => ({ googleToken: vi.fn() }));

const server = setupServer(...handlers);
beforeAll(() => server.listen({ onUnhandledRequest: "error" }));
afterEach(() => { cleanup(); server.resetHandlers(); sessionStorage.clear(); vi.restoreAllMocks(); });
afterAll(() => server.close());

const open = (path) => render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>);
const signedIn = (path, me = user) => {
  sessionStorage.setItem("access_token", "a");
  server.use(http.get("*/me", () => HttpResponse.json(me)));
  open(path);
};
const click = async (name, role = "button") => fireEvent.click(await screen.findByRole(role, { name }));
const fill = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const see = async (text) => expect(await screen.findByText(text)).toBeTruthy();
const heading = async (name) => expect(await screen.findByRole("heading", { name })).toBeTruthy();
const fail = (detail, status = 409) => () => HttpResponse.json({ detail }, { status });

test("guest searches, views an event and is asked to sign in", async () => {
  open("/");
  await screen.findByRole("link", { name: "Tech Meetup" });
  fill("Search events", "zzz");
  expect(screen.queryByRole("link", { name: "Tech Meetup" })).toBeNull();
  fill("Search events", "");
  await click("Tech Meetup", "link");
  await click("Buy ticket");
  await heading("Welcome back");
});

test("registers and signs out", async () => {
  open("/register");
  fireEvent.click(screen.getByLabelText("organizer"));
  await see(/admin must approve/);
  fireEvent.click(screen.getByLabelText("user"));
  fill("Email", "a@x.com");
  fill("Password", "password123");
  await click("Create account");
  await heading("Find your next event");
  await click("Sign out");
  await heading("Welcome back");
});

test("handles Google sign-in", async () => {
  server.use(http.get("*/me", () => HttpResponse.json(organizer)));
  googleToken.mockRejectedValueOnce(new Error("Popup closed"));
  open("/login");
  await click("Continue with Google");
  await see("Popup closed");
  googleToken.mockResolvedValueOnce("token");
  await click("Continue with Google");
  await heading("My events");
});

test("user buys and cancels a ticket", async () => {
  vi.spyOn(window, "confirm").mockReturnValue(true);
  signedIn("/events/1");
  await click("Buy ticket");
  await see("abc123");
  server.use(http.get("*/tickets", () => HttpResponse.json([])));
  await click("Cancel ticket");
  await see(/to get your first ticket/);
});

test("shows purchase errors", async () => {
  server.use(http.post("*/events/:id/tickets", fail("Sold out")));
  signedIn("/events/1");
  await click("Buy ticket");
  await see("Sold out");
});

test("organizer deletes, edits and adds events", async () => {
  vi.spyOn(window, "confirm").mockReturnValue(true);
  signedIn("/organizer", organizer);
  await see("0 sold, 100 left, KES 500");
  await click("Delete");
  await click("Edit", "link");
  await click("Save event");
  await click("Add event", "link");
  await heading("New event");
  const values = { Title: "Demo", Category: "Art", Venue: "Hall", City: "Nairobi", Starts: "2027-03-01T10:00",
    Ends: "2027-03-01T12:00", "Price (KES)": "0", Capacity: "10" };
  Object.entries(values).forEach(([label, value]) => fill(label, value));
  fill(/Description/, "A demo event for testing");
  await click("Save event");
  await heading("My events");
});

test("pending organizer must wait", async () => {
  signedIn("/organizer", { ...organizer, approved: false });
  await heading(/waiting for admin approval/);
});

test("admin approves and rejects", async () => {
  signedIn("/admin", { ...user, role: "admin" });
  await see("org@x.com");
  await click("Approve");
  await click("Reject");
});

test("renews an expired token", async () => {
  sessionStorage.setItem("access_token", "old");
  sessionStorage.setItem("refresh_token", "r");
  server.use(http.get("*/me", fail("Expired", 401), { once: true }));
  open("/tickets");
  await see("abc123");
});

test("signs out when renewal fails", async () => {
  sessionStorage.setItem("access_token", "old");
  sessionStorage.setItem("refresh_token", "old");
  server.use(http.get("*/me", fail("Expired", 401)), http.post("*/auth/refresh", fail("Expired", 401)));
  open("/tickets");
  await heading("Welcome back");
});