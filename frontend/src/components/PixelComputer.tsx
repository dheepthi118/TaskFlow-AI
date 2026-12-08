import { useEffect, useRef, useState } from "react";

const GREETING = "Hi! Have a nice day!";
const MOTIVATIONS = [
  "You've got this!",
  "One task at a time!",
  "Small steps, big progress!",
  "Keep going, superstar!",
  "You're doing better than you think!",
  "Take a breath. You're doing fine!",
  "Don't forget to take a break!",
  "Progress is progress!",
];

function nextMotivation(previous: string | null) {
  const options = MOTIVATIONS.filter((message) => message !== previous);
  return options[Math.floor(Math.random() * options.length)] ?? MOTIVATIONS[0];
}

export default function PixelComputer() {
  const [greetingVisible, setGreetingVisible] = useState(true);
  const [message, setMessage] = useState(GREETING);
  const [hovered, setHovered] = useState(false);
  const [touchOpen, setTouchOpen] = useState(false);
  const [keyboardOpen, setKeyboardOpen] = useState(false);
  const [facingLeft, setFacingLeft] = useState(false);
  const [bubbleOnRight, setBubbleOnRight] = useState(true);
  const lastMessageRef = useRef<string | null>(null);
  const companionRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const timer = window.setTimeout(() => setGreetingVisible(false), 2600);
    return () => window.clearTimeout(timer);
  }, []);

  const showMotivation = () => {
    const nextMessage = nextMotivation(lastMessageRef.current);
    lastMessageRef.current = nextMessage;
    setMessage(nextMessage);
    setGreetingVisible(false);
  };

  useEffect(() => {
    if (!touchOpen) return;
    const dismissOutside = (event: PointerEvent) => {
      if (companionRef.current && !companionRef.current.contains(event.target as Node)) {
        setTouchOpen(false);
      }
    };
    document.addEventListener("pointerdown", dismissOutside);
    return () => document.removeEventListener("pointerdown", dismissOutside);
  }, [touchOpen]);

  const chooseBubbleSide = () => {
    const bounds = companionRef.current?.getBoundingClientRect();
    if (bounds) setBubbleOnRight(bounds.left + bounds.width / 2 < window.innerWidth / 2);
  };

  const handlePointerEnter = (event: React.PointerEvent<HTMLButtonElement>) => {
    if (event.pointerType === "touch") return;
    chooseBubbleSide();
    setHovered(true);
    setTouchOpen(false);
    setKeyboardOpen(false);
    showMotivation();
  };

  const handlePointerDown = (event: React.PointerEvent<HTMLButtonElement>) => {
    if (event.pointerType !== "touch") return;
    event.preventDefault();
    chooseBubbleSide();
    if (touchOpen) {
      setTouchOpen(false);
    } else {
      setTouchOpen(true);
      showMotivation();
    }
  };

  const bubbleOpen = greetingVisible || hovered || touchOpen || keyboardOpen;
  const companionClass = [
    "pixel-companion",
    hovered || touchOpen || keyboardOpen ? "pixel-companion--paused" : "",
    facingLeft ? "pixel-companion--facing-left" : "",
    bubbleOnRight ? "pixel-companion--bubble-right" : "",
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <div
      ref={companionRef}
      className={companionClass}
      onAnimationIteration={(event) => {
        if (event.target === event.currentTarget) setFacingLeft((current) => !current);
      }}
    >
      <button
        type="button"
        className="pixel-companion__button"
        aria-label="TaskFlow Buddy. Hover or tap for encouragement."
        aria-expanded={bubbleOpen}
        aria-controls="pixel-computer-greeting"
        onPointerEnter={handlePointerEnter}
        onPointerLeave={(event) => {
          if (event.pointerType !== "touch") setHovered(false);
        }}
        onPointerDown={handlePointerDown}
        onClick={(event) => {
          if (event.detail === 0) {
            chooseBubbleSide();
            if (keyboardOpen) {
              setKeyboardOpen(false);
            } else {
              setKeyboardOpen(true);
              showMotivation();
            }
          }
        }}
        onBlur={() => setKeyboardOpen(false)}
      >
        <svg
          className="pixel-companion__computer"
          viewBox="0 0 64 64"
          role="img"
          aria-label="A smiling pixel-art desktop computer with little legs"
          shapeRendering="crispEdges"
        >
          <g className="pixel-companion__sprite">
            <rect x="14" y="58" width="36" height="3" fill="#171514" opacity=".38" />
            <rect x="7" y="5" width="50" height="42" rx="3" fill="#F5EBDD" />
            <rect x="10" y="8" width="44" height="36" fill="#4B3028" />
            <rect x="13" y="11" width="38" height="27" fill="#171514" />
            <rect x="16" y="14" width="32" height="21" fill="#211915" />
            <g className="pixel-companion__eyes-open">
              <rect className="pixel-companion__eye" x="22" y="20" width="4" height="6" fill="#F5EBDD" />
              <rect className="pixel-companion__eye" x="38" y="20" width="4" height="6" fill="#F5EBDD" />
            </g>
            <g className="pixel-companion__eyes-happy">
              <rect x="21" y="23" width="2" height="3" fill="#F5EBDD" />
              <rect x="23" y="21" width="3" height="2" fill="#F5EBDD" />
              <rect x="41" y="23" width="2" height="3" fill="#F5EBDD" />
              <rect x="38" y="21" width="3" height="2" fill="#F5EBDD" />
            </g>
            <rect x="18" y="28" width="3" height="2" fill="#781F27" />
            <rect x="43" y="28" width="3" height="2" fill="#781F27" />
            <g className="pixel-companion__smile">
              <rect x="27" y="29" width="3" height="3" fill="#E87932" />
              <rect x="30" y="31" width="5" height="2" fill="#E87932" />
              <rect x="35" y="29" width="3" height="3" fill="#E87932" />
            </g>
            <g className="pixel-companion__happy-smile">
              <rect x="26" y="28" width="3" height="3" fill="#E87932" />
              <rect x="29" y="31" width="8" height="3" fill="#E87932" />
              <rect x="37" y="28" width="3" height="3" fill="#E87932" />
            </g>
            <rect x="10" y="40" width="44" height="8" fill="#F5EBDD" />
            <rect x="10" y="40" width="44" height="2" fill="#E4CDB5" />
            <rect x="15" y="43" width="4" height="3" fill="#E87932" />
            <rect x="22" y="43" width="4" height="3" fill="#781F27" />
            <g className="pixel-companion__leg pixel-companion__leg--left">
              <rect x="20" y="47" width="5" height="6" fill="#4B3028" />
              <rect x="16" y="52" width="7" height="3" fill="#E87932" />
            </g>
            <g className="pixel-companion__leg pixel-companion__leg--right">
              <rect x="39" y="47" width="5" height="6" fill="#4B3028" />
              <rect x="41" y="52" width="7" height="3" fill="#E87932" />
            </g>
          </g>
        </svg>
      </button>
      <span
        id="pixel-computer-greeting"
        className={`pixel-companion__bubble${bubbleOpen ? " is-visible" : ""}`}
        aria-hidden={!bubbleOpen}
        role="status"
      >
        {greetingVisible && !hovered && !touchOpen && !keyboardOpen ? GREETING : message}
      </span>
    </div>
  );
}
