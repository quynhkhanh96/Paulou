// Paulou's mascot, redrawn as SVG from the README hero image. Inline SVG on
// purpose: sharp at any size, and no binary file in the Space repository.
// Decorative: the text next to it says everything a screen reader needs.

interface Props {
  className?: string;
  /** Leaf sways and sound waves reach the ear, while the learner waits. */
  listening?: boolean;
}

export function Mascot({ className = "", listening = false }: Props) {
  return (
    <svg
      className={`mascot ${listening ? "is-listening" : ""} ${className}`}
      viewBox="-60 90 1080 1545"
      aria-hidden="true"
      focusable="false"
    >
      <ellipse cx="504" cy="1570" rx="438" ry="52" fill="#ecd5bc" />
      {listening && (
        <g className="mascot-waves" fill="none" stroke="#da624a" strokeWidth="20" strokeLinecap="round">
          <path d="M62 632Q28 696 62 760" />
          <path d="M8 590Q-46 696 8 802" />
        </g>
      )}
      <path className="mascot-leaf" fill="#7d7d7d" d="M318 107C425 125 572 230 578 412C574 418 568 415 565 408C550 350 520 325 460 312C380 300 320 225 318 107Z" />

      {/* legs and shoes */}
      <path fill="#b98d78" d="M362 1330H468L455 1515H374ZM554 1330H660L645 1515H563Z" />
      <path fill="#a0705d" d="M554 1330H660L658 1360L557 1402Z" />
      <path fill="#243545" d="M374 1512H440Q495 1525 514 1576H374ZM563 1512H632Q688 1525 706 1576H563Z" />

      {/* right arm, body, left arm */}
      <g fill="none" strokeWidth="88">
        <path stroke="#d5ab8c" strokeLinecap="round" d="M822 1275L848 1332" />
        <path stroke="#62708b" d="M722 1015L824 1282" />
      </g>
      <rect x="277" y="957" width="460" height="379" rx="14" fill="#62708b" />
      <path fill="#525e7c" d="M291 957H367V1336H291Q277 1336 277 1322V971Q277 957 291 957Z" />
      <path fill="#243545" d="M367 957H475L547 1060L367 1334Z" />
      <path fill="#da624a" d="M612 957H723Q737 957 737 971V1330L547 1060Z" />
      <g fill="none" strokeWidth="86">
        <path stroke="#c08f76" strokeLinecap="round" d="M197 1275L174 1332" />
        <path stroke="#243545" strokeLinecap="round" d="M313 1033L236 1202" />
        <path stroke="#243545" d="M313 1033L197 1287" />
      </g>

      {/* head */}
      <path fill="#b28672" d="M200 460L400 454V920H205Q165 920 164 880L157 505Q156 462 200 460Z" />
      <path fill="none" stroke="#9a6d5b" strokeWidth="5" d="M215 470L222 590M282 465Q300 560 286 660T300 905M232 800L240 912" />
      <path fill="#e7caa6" d="M375 453L805 443Q845 442 847 482L856 868Q857 908 817 909L395 921Q353 922 351 880L335 495Q334 454 375 453Z" />
      <path fill="none" stroke="#d3aa82" strokeWidth="5" d="M385 470Q410 620 392 720T412 912M436 456L440 600M528 455Q520 560 534 640M672 452L668 620Q700 690 700 905M806 448L812 640M756 770Q745 850 775 900M520 830L512 912" />
      <rect x="150" y="600" width="131" height="192" rx="62" fill="#b9493a" />
      <ellipse cx="160" cy="696" rx="56" ry="96" fill="#e0684f" />
      <g className="mascot-eyes" fill="#23262f">
        <circle cx="482" cy="682" r="37" />
        <circle cx="747" cy="678" r="37" />
      </g>
      <path fill="none" stroke="#23262f" strokeWidth="26" strokeLinecap="round" d="M572 762Q616 820 660 760" />
    </svg>
  );
}
