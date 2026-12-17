"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import Logo from "./pop/Logo";
import { API_URL } from "../lib/api";
import style from "./HomeChrome.module.css";

export default function Header() {
  const [loading, setLoading] = useState(false);
  const router = useRouter();

  // Signed in -> the dashboard, otherwise the login page.
  async function handleUse() {
    setLoading(true);
    try {
      if (!localStorage.getItem("Login")) {
        router.push("/Auth/Login");
        return;
      }
      const response = await fetch(`${API_URL}/auth`, { credentials: "include" });
      router.push(response.ok ? "/Application" : "/Auth/Login");
    } catch (error) {
      console.error(error);
      router.push("/Auth/Login");
    }
  }

  return (
    <header className={style.header}>
      <div className={style.bar}>
        <Link href="/Home" className={style.brand} aria-label="Web-Vector home">
          <Logo size={42} />
        </Link>

        <nav className={style.nav} aria-label="Main">
          <a href="#how">How it works</a>
          <a href="#tones">Tones</a>
          <a href="#memory">Memory</a>
          <a href="#learning">Learning</a>
        </nav>

        <button type="button" onClick={handleUse} className={style.cta} disabled={loading}>
          {loading ? "Opening…" : "Open app"}
        </button>
      </div>
    </header>
  );
}
