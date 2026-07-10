import Image from "next/image";

// Sprite lives in public/images/mascot (synced from assets/mascot).
const SLEEPING_SPRITE = "/images/mascot/00-sleeping/sleeping_regular.png";

export function MascotHero() {
  return (
    <Image
      className="mascot-hero"
      src={SLEEPING_SPRITE}
      alt="Blob"
      width={1024}
      height={1024}
      sizes="(min-width: 900px) 720px, 480px"
      priority
    />
  );
}
