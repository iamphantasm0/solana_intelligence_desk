import { Wordmark } from "@/components/ui/Wordmark";
import { ConnectButton } from "@/components/wallet/ConnectButton";
import { HeaderCta, MainNav } from "./HeaderNav";
import { SearchBox } from "./SearchBox";

/** Flat bar: wordmark, main nav, search and the primary action. Wraps the nav to a second row below 1280px. */
export function Header() {
  return (
    <header className="z-20 border-b border-line bg-bg md:sticky md:top-0" data-print="hide">
      <div className="mx-auto flex max-w-[1340px] flex-wrap items-center gap-x-[22px] px-4 sm:px-8">
        <div className="flex h-[58px] items-center md:h-16">
          <Wordmark />
        </div>
        <MainNav />
        <div className="ml-auto flex h-[58px] min-w-0 flex-1 items-center justify-end gap-2.5 md:h-16 xl:flex-none">
          <SearchBox />
          <HeaderCta />
          <ConnectButton />
        </div>
      </div>
    </header>
  );
}
