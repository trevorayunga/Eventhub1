import { http, HttpResponse } from "msw";

export const event = {
  id: 1, owner_id: 2, title: "Tech Meetup", description: "Talks and networking",
  category: "Tech", venue: "iHub", city: "Nairobi", starts_at: "2099-02-12T18:00:00",
    ends_at: "2099-02-12T21:00:00", price: 500, capacity: 100, sold: 0, remaining: 100, image_url: "",
};
export const user = { id: 1, email: "a@x.com", role: "user", approved: true };
export const organizer = { id: 2, email: "org@x.com", role: "organizer", approved: true };
const ticket = { code: "abc123", price_paid: 500, event };

const json = (data) => () => HttpResponse.json(data);
const empty = () => new HttpResponse(null, { status: 204 });

export const handlers = [
  http.post("*/auth/:action", json({ access_token: "a", refresh_token: "r" })),
  http.get("*/me", json(user)),
  http.get("*/events", json([event])),
  http.get("*/events/:id", json(event)),
  http.post("*/events", json(event)),
  http.put("*/events/:id", json(event)),
  http.delete("*/events/:id", empty),
  http.post("*/events/:id/tickets", json(ticket)),
  http.get("*/tickets", json([ticket])),
  http.delete("*/tickets/:code", empty),
  http.get("*/admin/organizers", json([{ ...organizer, approved: false }])),
  http.post("*/admin/organizers/:id/:action", json(organizer)),
];