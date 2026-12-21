// One list for the home page, /projects and /projects/<id>.
// `id` matches the desk scene's hotspot ids (src/data/desk.json) and the object renders in public/art/.

export interface Section {
  heading: string;
  body?: string[];
  bullets?: string[];
  code?: string;
}

export interface Project {
  id: string;
  name: string;
  tagline: string;
  description: string;
  tech: string[];
  url: string;
  urlLabel: string;
  repo?: string;
  featured?: boolean;
  facts?: { k: string; v: string }[];
  shot?: { src: string; srcSmall?: string; alt: string; caption?: string };
  sections?: Section[];
}

export const projects: Project[] = [
  {
    id: "rvwasm",
    name: "rvwasm",
    tagline: "a linux desktop that runs inside a browser tab",
    description:
      "KDE Plasma 6 on Debian riscv64, running entirely in a browser tab. Linux compiled to WebAssembly, my own riscv64 to Wasm JIT, a native Wasm Plasma shell, and the GPU, video decoder and sound passed through to the browser.",
    tech: ["WebAssembly", "C", "JavaScript", "Qt / KDE"],
    url: "https://plasmaontheweb.com",
    urlLabel: "plasmaontheweb.com",
    repo: "https://github.com/Pogo-Bash/rvwasm",
    featured: true,
    facts: [
      { k: "distro", v: "debian riscv64" },
      { k: "desktop", v: "kde plasma 6" },
      { k: "cpu", v: "rv → wasm jit" },
      { k: "streamed", v: "nothing" },
    ],
    shot: {
      src: "/shots/rvwasm-plasma-1920.webp",
      srcSmall: "/shots/rvwasm-plasma-960.webp",
      alt: "KDE Plasma in a browser tab: Konsole, Kate, Dolphin and System Settings on one desktop",
      caption: "konsole, kate, dolphin and system settings in a chrome tab. not a video stream: it all runs on your machine.",
    },
    sections: [
      {
        heading: "what it is",
        body: [
          "rvwasm boots Debian (riscv64) with KDE Plasma in Chrome: Konsole, Dolphin, Kate, System Settings, Firefox, apt-get install, sound, GPU drawing and hardware video decoding.",
          "Nothing is streamed from a server. The machine runs on the visitor's own computer, inside the page; the server only hands out files and, optionally, a restricted network relay.",
        ],
      },
      {
        heading: "how it fits together",
        code: ` browser tab (the hardware)
 ├─ display ........ draws the windows (WebGL)
 ├─ gpu executor ... runs the machine's OpenGL on WebGL2 / WebGPU
 ├─ video decoder .. WebCodecs (the hardware decoder)
 ├─ audio player ... AudioWorklet
 └─ network ........ WebSocket to rvRelay
        │  one block of shared WebAssembly memory
 linux kernel compiled to WebAssembly (every task a Web Worker)
        │
 programs
 ├─ debian riscv64 programs ──► rv, the riscv64 → wasm jit
 └─ native wasm programs: the KDE shell (plasmashell, Qt 6)`,
      },
      {
        heading: "the interesting parts",
        bullets: [
          "rv runs Debian's unmodified riscv64 binaries by translating hot code to WebAssembly, which the browser then compiles to machine code.",
          "the KDE shell itself is compiled straight to WebAssembly, so the desktop stays responsive while programs are translated.",
          "the system disk is fetched in 1 MiB pieces as the machine reads them and kept in the browser's private file system.",
          "OpenGL, compressed video and audio cross the shared memory to the page, which runs them on the real GPU, decoder and speakers.",
        ],
      },
      {
        heading: "how it was made",
        body: [
          "Designed and directed by me and built with Claude through Claude Code: agents wrote most of the code, tooling and docs; I chose the direction, tested every build in the browser and decided what shipped.",
        ],
      },
    ],
  },
  {
    id: "codonsplice",
    name: "codonsplice",
    tagline: "the engine that runs genome queries",
    description:
      "SpliceQL, a SQL-like query language over genomic files, and CodonSplice, the engine that runs it: lexer, parser, bytecode compiler and stack VM, calling variants and coverage straight from BAM/VCF. Natively, embedded, or in the browser.",
    tech: ["Rust", "WebAssembly", "DSL", "Genomics"],
    url: "https://github.com/Pogo-Bash/codonsplice",
    urlLabel: "github",
    featured: true,
    facts: [
      { k: "input", v: "bam / vcf" },
      { k: "engine", v: "bytecode vm" },
      { k: "runs", v: "cli · tui · wasm" },
    ],
    sections: [
      {
        heading: "what it is",
        body: [
          "Write SpliceQL, point it at a BAM or VCF, and get variants, coverage, somatic calls or annotated records back, with no external runtime on the query path.",
        ],
        code: `FROM bam "tumor.bam"
WHERE chr = "7" AND pos >= 55000000 AND pos <= 55300000 AND depth > 30
CALL variants
WITH min_af = 0.05, min_base_quality = 20, reference = "chr7.fa"
INTO vcf "egfr.vcf"`,
      },
      {
        heading: "language and engine",
        code: `spliceql  (language)        →   codonsplice  (engine)
lexer → parser → ast        →   compiler → bytecode → vm → cnvlens-core`,
        body: [
          "SpliceQL turns source into an AST. CodonSplice compiles that AST to a compact stack-machine bytecode and runs it against real genomic data. The splice binary wraps both in a CLI and TUI, and the same engine compiles to WebAssembly for the browser.",
        ],
      },
      {
        heading: "what it is not",
        body: [
          "It is not a bcftools replacement: it covers the common 80% (variant calling, VCF set operations, normalization, tumor/normal pairing, annotation), each checked against a named reference tool.",
        ],
      },
    ],
  },
  {
    id: "spliceql",
    name: "spliceql + cnvlens",
    tagline: "the language, and the copy-number caller it grew out of",
    description:
      "SpliceQL is the query language codonsplice runs: FROM a BAM, WHERE a region, CALL variants, INTO a VCF. cnvlens is its use case: copy-number and SNV calling from a BAM, entirely in the browser, on one ~300 KB WebAssembly module. No server, no uploads.",
    tech: ["Rust", "WebAssembly", "Genomics", "D3"],
    url: "https://github.com/Pogo-Bash/spliceql",
    urlLabel: "spliceql on github",
    repo: "https://github.com/Pogo-Bash/cnvlens",
    facts: [
      { k: "language", v: "spliceql" },
      { k: "use case", v: "cnv calling" },
      { k: "wasm", v: "~300 kb" },
    ],
    sections: [
      {
        heading: "the language",
        body: [
          "SpliceQL reads like SQL over genomic files: pick a source, narrow it to a region and a depth, call something on it, and write the result. The spliceql crate is the language only (lexer, parser, AST); codonsplice compiles and runs it.",
        ],
        code: `FROM bam "sample.bam"
WHERE chr = "7" AND pos >= 55000000 AND pos <= 55300000
CALL variants
INTO vcf "egfr.vcf"`,
      },
      {
        heading: "the use case: cnvlens",
        body: [
          "cnvlens is where the genomics core started: drop a BAM into the page and get copy-number and SNV calls back without the file ever leaving your machine. Its Rust core, cnvlens-core, is what codonsplice's VM calls into.",
        ],
        bullets: [
          "pileup SNV caller with depth, quality, allele-frequency and strand-bias filters; VCF, JSON or CSV out",
          "read-depth amplification / deletion calls with adaptive thresholds, CBS-lite segmentation and GC correction",
          "Manhattan, allele-frequency, quality-vs-depth and genome-overview plots",
          "big BAMs persist between visits in the browser's private file system",
        ],
      },
      {
        heading: "honest limits",
        body: [
          "cnvlens was a scoped class project: SNVs only (no indels), simple segmentation, no truth-set validation, and not for clinical use. The demo is offline for now; the code is on GitHub.",
        ],
      },
    ],
  },
  {
    id: "webp2p",
    name: "webP2P",
    tagline: "file sharing that leaves no trace",
    description:
      "P2P encrypted file sharing. No server, no accounts, no cloud. Close your tabs and it's gone.",
    tech: ["Vue", "TypeScript", "WebRTC"],
    url: "https://github.com/Pogo-Bash/webP2P",
    urlLabel: "github",
    sections: [
      {
        heading: "what it is",
        body: [
          "Drop a file. You get one download link for the person who should receive it, and a few part links for friends who help share it. Part holders store and pass on encrypted pieces but never get the key. Everyone closes their tabs, and the file is gone.",
        ],
      },
      {
        heading: "how it works",
        bullets: [
          "files are split into chunks and encrypted in the browser (AES-256-GCM)",
          "chunks move directly between browsers over WebRTC; the server only helps peers find each other",
          "the key travels only in the download link's #fragment, which browsers never send to a server",
          "every chunk is checked against its SHA-256 hash after decryption",
        ],
      },
    ],
  },
  {
    id: "webacity",
    name: "webacity-",
    tagline: "audacity, but in your browser",
    description:
      "Multi-track audio editor with waveform views and WebAssembly-powered effects.",
    tech: ["JavaScript", "Vue", "C++", "WebAssembly"],
    url: "https://github.com/Pogo-Bash/webacity-",
    urlLabel: "github",
  },
];

export const byId = (id: string) => projects.find((p) => p.id === id);

// What's on the bench right now (home page). Keep it short and true.
export const now: { what: string; note: string }[] = [
  { what: "rvwasm", note: "memory protection for the riscv jit, so programs can fork for real" },
  { what: "codonsplice", note: "more of the common path, each op checked against a reference tool" },
  { what: "this site", note: "rebuilt it, desk and all, in blender" },
];
