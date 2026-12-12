import Image from 'next/image';
import Link from 'next/link';

import styles from '@/styles/admin/AppBar.module.scss';

/** Render the 40px admin top bar with the mark, the tool name and a way back to the public site. */
export default function AppBar() {
  return (
    <header className={styles.bar}>
      <Link href="/admin/" className={styles.brand}>
        <Image
          src="https://assets.opensanctions.org/images/ep/logo-icon-color.png"
          alt=""
          width={20}
          height={20}
        />
        EveryPolitician admin
      </Link>
      <div className={styles.end}>
        <Link href="/">View site</Link>
      </div>
    </header>
  );
}
