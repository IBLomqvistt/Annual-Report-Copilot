import { createRoot } from "react-dom/client";
import App from "./App.tsx";
import "./index.css";
import { getUserId } from "./lib/userSession";

// Initialize user ID on app load (creates if doesn't exist)
getUserId();

createRoot(document.getElementById("root")!).render(<App />);
