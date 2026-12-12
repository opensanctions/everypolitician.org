import AppBar from './AppBar';
import styles from '@/styles/admin/AdminShell.module.scss';

/** Frame every admin page in the app bar and a full-width main column that scrolls on its own. */
export default function AdminShell({ children }: React.PropsWithChildren) {
  return (
    <div className={styles.shell}>
      <AppBar />
      <main className={styles.main}>{children}</main>
    </div>
  );
}
