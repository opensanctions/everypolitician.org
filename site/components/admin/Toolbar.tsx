import styles from '@/styles/admin/Toolbar.module.scss';

/**
 * Head an admin view with its title.
 *
 * Use one per view, directly above the list or form it describes.
 */
export default function Toolbar({ title }: { title: string }) {
  return (
    <div className={styles.toolbar}>
      <h1 className={styles.title}>{title}</h1>
    </div>
  );
}
