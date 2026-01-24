import { createRoot } from "react-dom/client";
import { ClerkProvider } from "@clerk/clerk-react";
import { dark } from "@clerk/themes";
import App from "./App.tsx";
import "./index.css";

// Get Clerk publishable key from environment
const CLERK_PUBLISHABLE_KEY = import.meta.env.VITE_CLERK_PUBLISHABLE_KEY;

if (!CLERK_PUBLISHABLE_KEY) {
  console.warn(
    "Missing VITE_CLERK_PUBLISHABLE_KEY. Authentication will not work. " +
    "Add your Clerk publishable key to .env.local"
  );
}

createRoot(document.getElementById("root")!).render(
  <ClerkProvider
    publishableKey={CLERK_PUBLISHABLE_KEY || "pk_test_placeholder"}
    appearance={{
      baseTheme: dark,
      variables: {
        colorPrimary: "#3b82f6",
        colorBackground: "#0a0e1a",
        colorText: "#f8fafc",
        colorInputBackground: "#111827",
        colorInputText: "#f8fafc",
      },
      elements: {
        card: "bg-[#111827] border border-[#1e293b]",
        headerTitle: "text-white",
        headerSubtitle: "text-[#94a3b8]",
        socialButtonsBlockButton: "bg-[#1e293b] border-[#2d3748] hover:bg-[#2d3748]",
        formButtonPrimary: "bg-gradient-to-r from-blue-500 to-purple-500 hover:opacity-90",
        footerActionLink: "text-blue-400 hover:text-blue-300",
      },
    }}
  >
    <App />
  </ClerkProvider>
);
