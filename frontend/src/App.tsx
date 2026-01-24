import { useEffect } from "react";
import { Toaster } from "@/components/ui/toaster";
import { Toaster as Sonner } from "@/components/ui/sonner";
import { TooltipProvider } from "@/components/ui/tooltip";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Routes, Route } from "react-router-dom";
import { useAuth, useClerk } from "@clerk/clerk-react";
import Landing from "./pages/Landing";
import Index from "./pages/Index";
import NotFound from "./pages/NotFound";
import { setAuthTokenGetter } from "./lib/api";

const queryClient = new QueryClient();

// Check if Clerk is available (has valid publishable key)
const isClerkAvailable = !!import.meta.env.VITE_CLERK_PUBLISHABLE_KEY;

// Component to set up auth token for API calls (only used when Clerk is available)
const AuthTokenSetup = ({ children }: { children: React.ReactNode }) => {
  const { getToken } = useAuth();

  useEffect(() => {
    // Set the token getter so API calls include the auth token
    setAuthTokenGetter(getToken);
  }, [getToken]);

  return <>{children}</>;
};

// Wrapper that conditionally applies auth setup
const ConditionalAuthSetup = ({ children }: { children: React.ReactNode }) => {
  if (isClerkAvailable) {
    return <AuthTokenSetup>{children}</AuthTokenSetup>;
  }
  return <>{children}</>;
};

const App = () => (
  <QueryClientProvider client={queryClient}>
    <TooltipProvider>
      <Toaster />
      <Sonner />
      <ConditionalAuthSetup>
        <BrowserRouter>
          <Routes>
            <Route path="/" element={<Landing />} />
            <Route path="/chat" element={<Index />} />
            {/* ADD ALL CUSTOM ROUTES ABOVE THE CATCH-ALL "*" ROUTE */}
            <Route path="*" element={<NotFound />} />
          </Routes>
        </BrowserRouter>
      </ConditionalAuthSetup>
    </TooltipProvider>
  </QueryClientProvider>
);

export default App;
