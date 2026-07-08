import Link from 'next/link'
import Image from 'next/image'

export function LogoMark() {
  return (
    <div aria-label="Blob" className="logo-mark">
      <Link href='https://ponchii.com/'><Image src="/images/logo.png" alt="Logo" width={40} height={40} /></Link>
    </div>
  );
}
