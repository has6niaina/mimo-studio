// The only place where the address of the live studio is written. It changes with every new Cloudflare quick tunnel.
const STUDIO = "https://orlando-viewers-arrangement-extensive.trycloudflare.com";
const studioAnswers = () => fetch(STUDIO, { mode: "no-cors", cache: "no-store", signal: AbortSignal.timeout(8000) });
