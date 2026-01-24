import { useState, useEffect, useRef, ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import {
  Search,
  Brain,
  Target,
  Zap,
  Cpu,
  Server,
  AppWindow,
  ArrowRight,
  ChevronRight,
} from "lucide-react";

// Check if Clerk is available
const isClerkAvailable = !!import.meta.env.VITE_CLERK_PUBLISHABLE_KEY;

// Import Clerk components only if available
import * as ClerkReact from "@clerk/clerk-react";

// Wrapper components that handle missing Clerk gracefully
const SignedIn = ({ children }: { children: ReactNode }) => {
  if (!isClerkAvailable) return <>{children}</>;
  return <ClerkReact.SignedIn>{children}</ClerkReact.SignedIn>;
};

const SignedOut = ({ children }: { children: ReactNode }) => {
  if (!isClerkAvailable) return null;
  return <ClerkReact.SignedOut>{children}</ClerkReact.SignedOut>;
};

const SignInButton = ({ children, mode }: { children: ReactNode; mode?: string }) => {
  if (!isClerkAvailable) return <>{children}</>;
  return <ClerkReact.SignInButton mode={mode as any}>{children}</ClerkReact.SignInButton>;
};

const UserButton = (props: any) => {
  if (!isClerkAvailable) return null;
  return <ClerkReact.UserButton {...props} />;
};
import {
  Carousel,
  CarouselContent,
  CarouselItem,
  type CarouselApi,
} from "@/components/ui/carousel";
import Autoplay from "embla-carousel-autoplay";

// ============================================================================
// COMPONENTS
// ============================================================================

// Logo component with actual logo image - clickable
const Logo = ({
  size = "default",
  onClick
}: {
  size?: "small" | "default";
  onClick?: () => void;
}) => {
  return (
    <button
      onClick={onClick}
      className="flex items-center hover:opacity-80 transition-opacity cursor-pointer"
    >
      <img
        src="/logos/chainiq-logo.png"
        alt="ChainIQ"
        className="h-auto object-contain"
        style={{
          width: size === "small" ? "180px" : "220px",
        }}
      />
    </button>
  );
};

// Gradient button component
const GradientButton = ({
  children,
  onClick,
  size = "default",
}: {
  children: React.ReactNode;
  onClick?: () => void;
  size?: "default" | "large";
}) => {
  const sizeClasses =
    size === "large" ? "px-8 py-4 text-lg" : "px-6 py-2.5 text-sm";

  return (
    <button
      onClick={onClick}
      className={`
        ${sizeClasses}
        bg-gradient-to-r from-blue-500 to-purple-500
        text-white font-semibold rounded-full
        hover:shadow-lg hover:shadow-purple-500/25
        hover:scale-105
        transition-all duration-300
        flex items-center gap-2
      `}
    >
      {children}
    </button>
  );
};

// Feature card component
const FeatureCard = ({
  icon: Icon,
  title,
  description,
}: {
  icon: React.ComponentType<{ className?: string }>;
  title: string;
  description: string;
}) => (
  <div
    className="
      p-8 rounded-2xl
      bg-[#111827] border border-[#1e293b]
      hover:border-blue-500/50
      hover:shadow-lg hover:shadow-blue-500/10
      transition-all duration-300
      group
    "
  >
    <div
      className="
        w-14 h-14 rounded-xl
        bg-gradient-to-br from-blue-500/20 to-purple-500/20
        flex items-center justify-center mb-6
        group-hover:scale-110 transition-transform duration-300
      "
    >
      <Icon className="w-7 h-7 text-purple-400" />
    </div>
    <h3 className="text-xl font-semibold text-white mb-3">{title}</h3>
    <p className="text-[#94a3b8] leading-relaxed">{description}</p>
  </div>
);

// Value chain box component
const ChainBox = ({
  icon: Icon,
  label,
  status,
  isActive = false,
}: {
  icon: React.ComponentType<{ className?: string }>;
  label: string;
  status: string;
  isActive?: boolean;
}) => (
  <div className="flex flex-col items-center gap-3">
    <div
      className={`
        px-6 py-5 md:px-8 md:py-6 rounded-xl flex flex-col items-center gap-3 min-w-[100px] md:min-w-[140px]
        transition-all duration-300
        ${isActive ? "shadow-lg shadow-purple-500/20" : "bg-[#111827] border border-[#1e293b]"}
      `}
      style={
        isActive
          ? {
              background:
                "linear-gradient(#111827, #111827) padding-box, linear-gradient(135deg, #3b82f6, #8b5cf6) border-box",
              border: "2px solid transparent",
            }
          : {}
      }
    >
      <Icon
        className={`w-6 h-6 md:w-8 md:h-8 ${isActive ? "text-purple-400" : "text-[#94a3b8]"}`}
      />
      <span
        className={`text-xs md:text-sm font-semibold ${isActive ? "text-white" : "text-[#94a3b8]"}`}
      >
        {label}
      </span>
    </div>
    <span
      className={`text-xs font-medium ${isActive ? "text-green-400" : "text-[#64748b]"}`}
    >
      {status}
    </span>
  </div>
);

// Company card component
const CompanyCard = ({
  ticker,
  name,
  description,
  logoUrl,
}: {
  ticker: string;
  name: string;
  description: string;
  logoUrl?: string;
}) => (
  <div
    className="
      p-5 md:p-6 rounded-xl
      bg-[#111827] border border-[#1e293b]
      hover:border-purple-500/50
      transition-all duration-300
      text-center
      group
    "
  >
    {/* Logo or ticker fallback */}
    <div className="h-10 md:h-12 flex items-center justify-center mb-3">
      {logoUrl ? (
        <img
          src={logoUrl}
          alt={name}
          className="h-8 md:h-10 w-auto object-contain brightness-0 invert opacity-70 group-hover:opacity-100 transition-opacity"
        />
      ) : (
        <div className="text-2xl md:text-3xl font-bold bg-gradient-to-r from-blue-400 to-purple-400 bg-clip-text text-transparent">
          {ticker}
        </div>
      )}
    </div>
    <div className="text-white font-semibold mb-2 text-sm md:text-base">{name}</div>
    <div className="text-xs md:text-sm text-[#94a3b8]">{description}</div>
  </div>
);

// Example Q&A card component for carousel
const ExampleQACard = ({
  question,
  headline,
  answer,
}: {
  question: string;
  headline: string;
  answer: string;
}) => (
  <div
    className="
      rounded-2xl bg-[#111827] border border-[#1e293b]
      p-4 md:p-6 text-left
      shadow-2xl shadow-purple-500/10
      hover:border-purple-500/30 hover:scale-[1.01]
      transition-all duration-300
    "
  >
    {/* Mock chat header */}
    <div className="flex items-center gap-2 md:gap-3 mb-4 md:mb-5 pb-3 md:pb-4 border-b border-[#1e293b]">
      <div className="w-2.5 h-2.5 md:w-3 md:h-3 rounded-full bg-red-500/60" />
      <div className="w-2.5 h-2.5 md:w-3 md:h-3 rounded-full bg-yellow-500/60" />
      <div className="w-2.5 h-2.5 md:w-3 md:h-3 rounded-full bg-green-500/60" />
      <span className="ml-2 md:ml-4 text-xs md:text-sm text-[#64748b]">
        ChainIQ Chat
      </span>
    </div>

    {/* User question */}
    <div className="flex justify-end mb-3 md:mb-4">
      <div className="bg-gradient-to-r from-blue-500 to-purple-500 rounded-2xl rounded-br-md px-3 md:px-4 py-2 md:py-3 max-w-[85%] md:max-w-md">
        <p className="text-xs md:text-sm text-white">{question}</p>
      </div>
    </div>

    {/* AI response */}
    <div className="flex justify-start">
      <div className="bg-[#1e293b] rounded-2xl rounded-bl-md px-3 md:px-4 py-2 md:py-3 max-w-[90%] md:max-w-lg">
        <p className="text-xs md:text-sm text-white font-semibold mb-1 md:mb-2">
          {headline}
        </p>
        <p className="text-xs md:text-sm text-[#94a3b8] leading-relaxed">
          {answer}
        </p>
      </div>
    </div>
  </div>
);

// Example Q&As data
const exampleQAs = [
  {
    question: "Compare Palantir and Snowflake's revenue growth in 2024",
    headline: "Palantir outpaced Snowflake in FY2024 revenue growth",
    answer:
      "PLTR grew 29% YoY to $2.87B [1], accelerating from 17% in FY2023. SNOW grew 26% to $3.4B [2], decelerating from 36%...",
  },
  {
    question: "Is Palantir's government business a risk or a moat?",
    headline: "Government concentration is now a strength, not a weakness",
    answer:
      "Gov revenue hit $1.2B (+14% YoY) but now represents only 42% of total [1], down from 56% in 2022. The shift to commercial (58% of revenue, +54% growth) means PLTR gets defense contract stability PLUS enterprise upside...",
  },
  {
    question: "Which company has the strongest net retention and why does it matter?",
    headline: "Snowflake leads with 127% NRR, but the gap is narrowing",
    answer:
      "SNOW's consumption model drives expansion as customers use more compute [1]. DDOG follows at 115% [2], while PLTR improved to 118% [3]. NRR above 120% = customers spend 20%+ more each year without new sales...",
  },
  {
    question: "What's happening with Palantir stock today?",
    headline: "PLTR is trading at $78.45, up 3.2% on strong volume",
    answer:
      "The move follows yesterday's announcement of a $480M Army contract extension [1]. Volume is 1.4x the 30-day average. Analyst sentiment remains bullish with 12 buy ratings vs 4 holds...",
  },
];

// ============================================================================
// MAIN COMPONENT
// ============================================================================
const Landing = () => {
  const navigate = useNavigate();
  const [carouselApi, setCarouselApi] = useState<CarouselApi>();
  const [currentSlide, setCurrentSlide] = useState(0);

  // Autoplay plugin ref - must be created with useRef to persist across renders
  const autoplayPlugin = useRef(
    Autoplay({ delay: 5000, stopOnInteraction: false, stopOnMouseEnter: true })
  );

  // Update current slide when carousel changes
  useEffect(() => {
    if (!carouselApi) return;

    const onSelect = () => {
      setCurrentSlide(carouselApi.selectedScrollSnap());
    };

    carouselApi.on("select", onSelect);
    onSelect(); // Set initial state

    return () => {
      carouselApi.off("select", onSelect);
    };
  }, [carouselApi]);

  const scrollToSection = (id: string) => {
    document.getElementById(id)?.scrollIntoView({ behavior: "smooth" });
  };

  return (
    <div className="min-h-screen bg-[#0a0e1a] text-white overflow-x-hidden">
      {/* ================================================================== */}
      {/* NAVBAR */}
      {/* ================================================================== */}
      <nav className="fixed top-0 left-0 right-0 z-50 h-[72px] bg-[#0a0e1a]/80 backdrop-blur-lg border-b border-[#1e293b]/50">
        <div className="max-w-7xl mx-auto px-4 md:px-6 h-full flex items-center justify-between">
          <Logo onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })} />

          {/* Nav Links - Hidden on mobile */}
          <div className="hidden md:flex items-center gap-8">
            <button
              onClick={() => scrollToSection("how-it-works")}
              className="text-[#94a3b8] hover:text-white transition-colors text-sm font-medium"
            >
              How it Works
            </button>
            <button
              onClick={() => scrollToSection("coverage")}
              className="text-[#94a3b8] hover:text-white transition-colors text-sm font-medium"
            >
              Coverage
            </button>
            <button
              onClick={() => scrollToSection("about")}
              className="text-[#94a3b8] hover:text-white transition-colors text-sm font-medium"
            >
              About
            </button>
          </div>

          <SignedOut>
            <SignInButton mode="modal">
              <button
                className="
                  px-6 py-2.5 text-sm
                  bg-gradient-to-r from-blue-500 to-purple-500
                  text-white font-semibold rounded-full
                  hover:shadow-lg hover:shadow-purple-500/25
                  hover:scale-105
                  transition-all duration-300
                  flex items-center gap-2
                "
              >
                <span className="hidden sm:inline">Sign In</span>
                <span className="sm:hidden">Sign In</span>
              </button>
            </SignInButton>
          </SignedOut>

          <SignedIn>
            <div className="flex items-center gap-3">
              <GradientButton onClick={() => navigate("/chat")}>
                <span className="hidden sm:inline">Go to Chat</span>
                <span className="sm:hidden">Chat</span>
                <ArrowRight className="w-4 h-4" />
              </GradientButton>
              <UserButton
                afterSignOutUrl="/"
                appearance={{
                  elements: {
                    avatarBox: "w-9 h-9",
                  },
                }}
              />
            </div>
          </SignedIn>
        </div>
      </nav>

      {/* ================================================================== */}
      {/* HERO SECTION */}
      {/* ================================================================== */}
      <section className="pt-[120px] md:pt-[160px] pb-[80px] md:pb-[120px] px-4 md:px-6">
        <div className="max-w-4xl mx-auto text-center">
          {/* Badge */}
          <div className="inline-flex items-center gap-2 px-4 py-1.5 rounded-full border border-purple-500/30 bg-purple-500/10 mb-6 md:mb-8">
            <span className="text-[10px] md:text-xs font-semibold tracking-[0.1em] text-purple-400 uppercase">
              AI-Powered Research
            </span>
          </div>

          {/* Headline */}
          <h1
            className="text-[32px] md:text-[56px] leading-[1.1] font-bold mb-4 md:mb-6 px-2"
            style={{ letterSpacing: "-0.02em" }}
          >
            Instant Intelligence on the{" "}
            <span className="bg-gradient-to-r from-blue-400 to-purple-400 bg-clip-text text-transparent">
              AI Value Chain
            </span>
          </h1>

          {/* Subheadline */}
          <p className="text-base md:text-xl text-[#94a3b8] mb-8 md:mb-10 max-w-2xl mx-auto leading-relaxed px-2">
            Stop digging through 200-page 10-Ks. Get analyst-quality insights on
            AI companies in seconds.
          </p>

          {/* CTA */}
          <div className="flex flex-col items-center gap-4">
            <SignedOut>
              <SignInButton mode="modal">
                <button
                  className="
                    px-8 py-4 text-lg
                    bg-gradient-to-r from-blue-500 to-purple-500
                    text-white font-semibold rounded-full
                    hover:shadow-lg hover:shadow-purple-500/25
                    hover:scale-105
                    transition-all duration-300
                    flex items-center gap-2
                  "
                >
                  Get Started Free <ArrowRight className="w-5 h-5" />
                </button>
              </SignInButton>
            </SignedOut>

            <SignedIn>
              <GradientButton size="large" onClick={() => navigate("/chat")}>
                Go to Chat <ArrowRight className="w-5 h-5" />
              </GradientButton>
            </SignedIn>

            <p className="text-xs md:text-sm text-[#64748b]">
              <SignedOut>
                Free Google sign-in · 5 companies · 55 SEC filings
              </SignedOut>
              <SignedIn>
                5 companies · 55 SEC filings
              </SignedIn>
            </p>
          </div>

          {/* Chat Preview Carousel */}
          <div className="mt-12 md:mt-16 relative px-2">
            <Carousel
              setApi={setCarouselApi}
              opts={{
                loop: true,
                align: "center",
              }}
              plugins={[autoplayPlugin.current]}
              className="max-w-3xl mx-auto"
            >
              <CarouselContent>
                {exampleQAs.map((qa, index) => (
                  <CarouselItem key={index}>
                    <ExampleQACard {...qa} />
                  </CarouselItem>
                ))}
              </CarouselContent>
            </Carousel>

            {/* Navigation dots */}
            <div className="flex justify-center gap-2 mt-6">
              {exampleQAs.map((_, index) => (
                <button
                  key={index}
                  onClick={() => carouselApi?.scrollTo(index)}
                  className={`
                    h-2 rounded-full transition-all duration-300
                    ${currentSlide === index
                      ? "w-6 bg-gradient-to-r from-blue-500 to-purple-500"
                      : "w-2 bg-[#1e293b] hover:bg-[#374151]"
                    }
                  `}
                  aria-label={`Go to example ${index + 1}`}
                />
              ))}
            </div>

            {/* Glow effect */}
            <div className="absolute inset-0 -z-10 bg-gradient-to-r from-blue-500/20 to-purple-500/20 blur-3xl rounded-full scale-75" />
          </div>
        </div>
      </section>

      {/* ================================================================== */}
      {/* WHY CHAINIQ SECTION */}
      {/* ================================================================== */}
      <section id="how-it-works" className="py-[80px] md:py-[120px] px-4 md:px-6 bg-[#0f1629]">
        <div className="max-w-6xl mx-auto">
          <h2
            className="text-2xl md:text-4xl font-semibold text-center mb-10 md:mb-16"
            style={{ letterSpacing: "-0.01em" }}
          >
            Why ChainIQ?
          </h2>

          <div className="grid md:grid-cols-2 lg:grid-cols-4 gap-6 md:gap-6">
            <FeatureCard
              icon={Search}
              title="SEC Filings"
              description="Instant access to 10-K and 10-Q filings. Revenue, margins, risk factors - all searchable."
            />
            <FeatureCard
              icon={Zap}
              title="Real-Time Data"
              description="Live stock prices, breaking news, and analyst ratings. Always current."
            />
            <FeatureCard
              icon={Brain}
              title="AI-Native Insights"
              description="Not data dumps. Analyst-quality commentary on what the numbers mean."
            />
            <FeatureCard
              icon={Target}
              title="Auto-Research"
              description="Missing a filing? We'll download it from SEC EDGAR automatically."
            />
          </div>
        </div>
      </section>

      {/* ================================================================== */}
      {/* AI VALUE CHAIN SECTION */}
      {/* ================================================================== */}
      <section className="py-[80px] md:py-[120px] px-4 md:px-6">
        <div className="max-w-6xl mx-auto">
          <h2
            className="text-2xl md:text-4xl font-semibold text-center mb-3 md:mb-4"
            style={{ letterSpacing: "-0.01em" }}
          >
            The AI Value Chain
          </h2>
          <p className="text-[#94a3b8] text-center mb-10 md:mb-16 text-sm md:text-lg">
            We're building comprehensive coverage across the entire stack
          </p>

          {/* Value Chain Visual */}
          <div className="flex flex-wrap items-start justify-center gap-2 md:gap-6 mb-10 md:mb-12">
            <ChainBox icon={Zap} label="ENERGY" status="Coming Soon" />
            <ChevronRight className="w-5 h-5 md:w-6 md:h-6 text-[#1e293b] mt-8 hidden md:block" />
            <ChainBox icon={Cpu} label="SEMIS" status="Coming Soon" />
            <ChevronRight className="w-5 h-5 md:w-6 md:h-6 text-[#1e293b] mt-8 hidden md:block" />
            <ChainBox icon={Server} label="INFRA" status="Coming Soon" />
            <ChevronRight className="w-5 h-5 md:w-6 md:h-6 text-[#1e293b] mt-8 hidden md:block" />
            <ChainBox
              icon={AppWindow}
              label="APPS"
              status="LIVE NOW"
              isActive
            />
          </div>

          {/* Company tickers */}
          <div className="flex flex-wrap items-center justify-center gap-2 md:gap-4 mb-6 md:mb-8">
            {["PLTR", "SNOW", "DDOG", "MDB", "CRWD"].map((ticker) => (
              <span
                key={ticker}
                className="px-3 md:px-4 py-1.5 md:py-2 rounded-lg bg-[#111827] border border-[#1e293b] text-xs md:text-sm font-semibold text-[#94a3b8]"
              >
                {ticker}
              </span>
            ))}
          </div>

          <p className="text-center text-[#64748b] text-xs md:text-sm">
            Full value chain coverage coming 2026
          </p>
        </div>
      </section>

      {/* ================================================================== */}
      {/* COVERAGE SECTION */}
      {/* ================================================================== */}
      <section id="coverage" className="py-[80px] md:py-[120px] px-4 md:px-6 bg-[#0f1629]">
        <div className="max-w-6xl mx-auto">
          <h2
            className="text-2xl md:text-4xl font-semibold text-center mb-10 md:mb-16"
            style={{ letterSpacing: "-0.01em" }}
          >
            What's Inside
          </h2>

          <div className="grid grid-cols-2 md:grid-cols-5 gap-3 md:gap-4">
            <CompanyCard
              ticker="PLTR"
              name="Palantir"
              description="Government & Commercial AI"
              logoUrl="/logos/palantir.svg"
            />
            <CompanyCard
              ticker="SNOW"
              name="Snowflake"
              description="Data Cloud & AI Infrastructure"
              logoUrl="/logos/snowflake.svg"
            />
            <CompanyCard
              ticker="DDOG"
              name="Datadog"
              description="Observability & AI Ops"
              logoUrl="/logos/datadog.svg"
            />
            <CompanyCard
              ticker="MDB"
              name="MongoDB"
              description="Database for AI Apps"
              logoUrl="/logos/mongodb.svg"
            />
            <CompanyCard
              ticker="CRWD"
              name="CrowdStrike"
              description="AI-Powered Cybersecurity"
              logoUrl="/logos/crowdstrike.svg"
            />
          </div>
        </div>
      </section>

      {/* ================================================================== */}
      {/* FOUNDERS SECTION */}
      {/* ================================================================== */}
      <section id="about" className="py-[80px] md:py-[120px] px-4 md:px-6">
        <div className="max-w-4xl mx-auto text-center">
          <h2
            className="text-2xl md:text-4xl font-semibold mb-8 md:mb-12"
            style={{ letterSpacing: "-0.01em" }}
          >
            Built by Finance Professionals
          </h2>

          {/* Bank logos - inverted to white for dark background */}
          <div className="flex flex-col sm:flex-row items-center justify-center gap-4 md:gap-8 mb-8 md:mb-12">
            <div className="px-6 md:px-8 py-3 md:py-4 rounded-xl bg-[#111827] border border-[#1e293b] flex items-center justify-center">
              <img
                src="/logos/Morgan_Stanley_Logo_1.svg.png"
                alt="Morgan Stanley"
                className="h-8 md:h-10 w-auto object-contain brightness-0 invert opacity-80"
              />
            </div>
            <div className="px-6 md:px-8 py-3 md:py-4 rounded-xl bg-[#111827] border border-[#1e293b] flex items-center justify-center">
              <img
                src="/logos/Citi.svg.png"
                alt="Citi"
                className="h-8 md:h-10 w-auto object-contain brightness-0 invert opacity-80"
              />
            </div>
          </div>

          {/* Quote */}
          <blockquote className="text-base md:text-xl text-[#94a3b8] italic max-w-2xl mx-auto mb-4 md:mb-6 leading-relaxed px-2">
            "We built ChainIQ because we got tired of Ctrl+F through 200-page
            filings. AI investors deserve better tools."
          </blockquote>

          <p className="text-[#64748b] text-sm md:text-base">
            — Former Morgan Stanley and Citi Investment Banking
          </p>
        </div>
      </section>

      {/* ================================================================== */}
      {/* FINAL CTA SECTION */}
      {/* ================================================================== */}
      <section
        className="py-[100px] md:py-[160px] px-4 md:px-6"
        style={{
          background: "linear-gradient(180deg, #0a0e1a 0%, #111827 100%)",
        }}
      >
        <div className="max-w-4xl mx-auto text-center">
          <h2
            className="text-2xl md:text-4xl font-semibold mb-6 md:mb-8"
            style={{ letterSpacing: "-0.01em" }}
          >
            Ready to upgrade your research?
          </h2>

          <SignedOut>
            <SignInButton mode="modal">
              <button
                className="
                  px-8 py-4 text-lg
                  bg-gradient-to-r from-blue-500 to-purple-500
                  text-white font-semibold rounded-full
                  hover:shadow-lg hover:shadow-purple-500/25
                  hover:scale-105
                  transition-all duration-300
                  flex items-center gap-2
                "
              >
                Get Started Free <ArrowRight className="w-5 h-5" />
              </button>
            </SignInButton>
          </SignedOut>

          <SignedIn>
            <GradientButton size="large" onClick={() => navigate("/chat")}>
              Go to Chat <ArrowRight className="w-5 h-5" />
            </GradientButton>
          </SignedIn>

          <p className="mt-4 md:mt-6 text-[#64748b] text-sm md:text-base">
            <SignedOut>
              Free Google sign-in · Start asking questions in seconds
            </SignedOut>
            <SignedIn>
              Start asking questions in seconds
            </SignedIn>
          </p>
        </div>
      </section>

      {/* ================================================================== */}
      {/* FOOTER */}
      {/* ================================================================== */}
      <footer className="py-8 md:py-12 px-4 md:px-6 border-t border-[#1e293b]">
        <div className="max-w-6xl mx-auto flex flex-col md:flex-row items-center justify-between gap-4 md:gap-6">
          <Logo size="small" />

          <div className="flex items-center gap-6 md:gap-8">
            <a
              href="#"
              className="text-xs md:text-sm text-[#64748b] hover:text-white transition-colors"
            >
              Privacy
            </a>
            <a
              href="#"
              className="text-xs md:text-sm text-[#64748b] hover:text-white transition-colors"
            >
              Terms
            </a>
            <a
              href="#"
              className="text-xs md:text-sm text-[#64748b] hover:text-white transition-colors"
            >
              Contact
            </a>
          </div>

          <span className="text-xs md:text-sm text-[#64748b]">© 2025 ChainIQ</span>
        </div>
      </footer>
    </div>
  );
};

export default Landing;
