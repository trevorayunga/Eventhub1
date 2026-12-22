import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import App from "./App";
import "./index.css";

async function start() {
  if (import.meta.env.VITE_MOCK === "true") {
    try {
      const { setupWorker } = await import("msw/browser");
      const { handlers } = await import("./mocks");
      await setupWorker(...handlers).start();
    } catch (error) {
      console.error("Mocking failed to start:", error);
    }
  }
  createRoot(document.getElementById("root")).render(
    <BrowserRouter><App /></BrowserRouter>
  );
}

start();