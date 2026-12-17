import Link from "next/link";
import Logo from "./pop/Logo";
import { RoughRule } from "./pop/Doodles";
import style from "./AppChrome.module.css";

export default function AppHeader() {
  return (
    <header className={style.header}>
      <Link href="/Application" className={style.brand} aria-label="Web-Vector dashboard">
        <Logo size={36} />
      </Link>
      <RoughRule className={style.rule} />
    </header>
  );
}
