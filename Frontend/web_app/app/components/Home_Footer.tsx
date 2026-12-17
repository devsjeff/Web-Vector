import Link from "next/link";
import Logo from "./pop/Logo";
import { RoughRule } from "./pop/Doodles";
import style from "./HomeChrome.module.css";

export default function Home_Footer() {
  return (
    <footer className={style.footer}>
      <div className={style.footerInner}>
        <div className={style.footerBrand}>
          <Logo stacked light size={64} />
          <p>
            Web-Vector is software you run yourself. Your chats and memories stay in your own database. Only the text needed for a reply goes to the model provider
            you choose.
          </p>
        </div>

        <ul className={style.footerLinks}>
          <li>
            <Link href="/Auth/Signup">Create an account</Link>
          </li>
          <li>
            <Link href="/Auth/Login">Sign in</Link>
          </li>
          <li>
            <a href="#how">How it works</a>
          </li>
          <li>
            <a href="#tones">Tones</a>
          </li>
          <li>
            <a href="#memory">Memory</a>
          </li>
        </ul>

        <Link href="/Auth/Signup" className={style.footerCta}>
          Create your account
        </Link>
      </div>

      <div className={style.footerBottom}>
        <RoughRule className={style.footerRule} />
        <p>© 2026 Web-Vector</p>
      </div>
    </footer>
  );
}
