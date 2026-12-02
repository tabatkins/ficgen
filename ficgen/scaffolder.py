"""Scaffold new archives, single-document stories, and multi-chapter story directories."""

from __future__ import annotations

import re
import textwrap
from dataclasses import dataclass, replace
from pathlib import Path

from . import t
from .kdlMeta import StoryParseError, formatKdlListLine, formatKdlString
from .models import (
    DEFAULT_CUSTOM_CSS_NAME,
    DEFAULT_MONO_FONT,
    DEFAULT_SANS_FONT,
    DEFAULT_SERIF_FONT,
    DEFAULT_STORIES_DIR_NAME,
    RESERVED_OUTPUT_SLUGS,
    slugify,
)
from .stamper import defaultTodayDate, validateDateString

_SAFE_SLUG_RE: t.Final[re.Pattern[str]] = re.compile(r"^[a-z0-9][a-z0-9-]*$")


@dataclass(slots=True)
class InitOptions:
    """Options for initializing a new story directory."""

    storiesDir: Path
    title: str
    slug: str = ""
    multiChapter: bool = False
    chapterCount: int = 1
    published: bool = False
    nsfw: bool = False
    dateValue: str = ""
    fandoms: t.MetadataList = ()
    categories: t.MetadataList = ()
    relationships: t.MetadataList = ()
    characters: t.MetadataList = ()
    tags: t.MetadataList = ()


@dataclass(slots=True)
class InitResult:
    """Paths created when scaffolding a new story."""

    storyDir: Path
    slug: str
    createdFiles: tuple[Path, ...]


@dataclass(slots=True)
class SiteInitResult:
    """Paths created when initializing a new ficgen archive directory."""

    siteDir: Path
    configPath: Path
    storiesDir: Path
    createdFiles: tuple[Path, ...]


def resolveStorySlug(title: str, explicitSlug: str) -> str:
    """Validate an explicit slug or derive one cleanly from the story title."""
    cleanedTitle = title.strip()
    if not cleanedTitle:
        msg = "Story title cannot be empty."
        raise StoryParseError(msg)

    slug = explicitSlug.strip() or slugify(cleanedTitle)
    if not _SAFE_SLUG_RE.match(slug):
        msg = (
            f"Invalid story slug {slug!r}: must start with a lowercase letter or digit "
            + "and contain only lowercase letters, digits, and hyphens."
        )
        raise StoryParseError(msg)
    if slug.lower() in RESERVED_OUTPUT_SLUGS:
        msg = (
            f"Invalid story slug {slug!r}: conflicts with a reserved site output path (pass --slug to choose another)."
        )
        raise StoryParseError(msg)
    return slug


def _kdlListOrEmpty(nodeName: str, values: t.MetadataList) -> str:
    """Format a KDL list line, always emitting an empty placeholder when unset."""
    line = formatKdlListLine(nodeName, values, emitEmpty=True)
    assert line is not None
    return line


def _buildStoryMetadataLines(options: InitOptions, *, includeTitle: bool, includePublishState: bool) -> list[str]:
    """Build KDL metadata lines shared by single-doc index.md and multi-chapter story.kdl."""
    lines: list[str] = []
    if includeTitle:
        lines.append(f"title {formatKdlString(options.title.strip())}")
    lines.append(_kdlListOrEmpty("fandoms", options.fandoms))
    lines.append(_kdlListOrEmpty("categories", options.categories))
    lines.append(_kdlListOrEmpty("characters", options.characters))
    lines.append(_kdlListOrEmpty("relationships", options.relationships))
    lines.append(_kdlListOrEmpty("tags", options.tags))

    if options.nsfw:
        lines.append("nsfw #true")

    if includePublishState:
        if options.dateValue:
            lines.append(f"date {formatKdlString(options.dateValue)}")
        elif options.published:
            lines.append(f"date {formatKdlString(defaultTodayDate())}")
        if not options.published:
            lines.append("published #false")

    return lines


def _buildChapterContent(chapterNum: int, *, published: bool, dateValue: str) -> str:
    """Build starter Markdown content for a chapter file."""
    metaLines: list[str] = [f"chapter {chapterNum}"]
    if dateValue:
        metaLines.append(f"date {formatKdlString(dateValue)}")
    elif published:
        metaLines.append(f"date {formatKdlString(defaultTodayDate())}")
    if not published:
        metaLines.append("published #false")

    metaBlock = "\n".join(metaLines)
    return f"```metadata\n{metaBlock}\n```\n\n"


def initStory(options: InitOptions) -> InitResult:
    """Create a new story directory with starter KDL and Markdown files."""
    title = options.title.strip()
    slug = resolveStorySlug(title, options.slug)

    if options.chapterCount < 1:
        msg = f"Chapter count must be >= 1, got {options.chapterCount}."
        raise StoryParseError(msg)

    validatedDate = validateDateString(options.dateValue) if options.dateValue.strip() else ""
    effective = replace(
        options,
        title=title,
        slug=slug,
        multiChapter=options.multiChapter or options.chapterCount > 1,
        dateValue=validatedDate,
    )

    storyDir = effective.storiesDir / slug
    if storyDir.exists():
        msg = f"Story directory already exists: {storyDir}"
        raise StoryParseError(msg)

    storyDir.mkdir(parents=True, exist_ok=False)
    created: list[Path] = []

    if not effective.multiChapter:
        metaLines = _buildStoryMetadataLines(effective, includeTitle=False, includePublishState=True)
        indexPath = storyDir / "index.md"
        indexContent = f"# {title}\n\n```metadata\n" + "\n".join(metaLines) + "\n```\n\n"
        indexPath.write_text(indexContent, encoding="utf-8")
        created.append(indexPath)
    else:
        storyMetaLines = _buildStoryMetadataLines(effective, includeTitle=True, includePublishState=False)
        storyMetaLines.append('// summary ""')
        storyKdlPath = storyDir / "story.kdl"
        storyKdlPath.write_text("\n".join(storyMetaLines) + "\n", encoding="utf-8")
        created.append(storyKdlPath)

        for chapterNum in range(1, effective.chapterCount + 1):
            chapterPath = storyDir / f"ch{chapterNum}.md"
            chapterContent = _buildChapterContent(
                chapterNum,
                published=effective.published,
                dateValue=effective.dateValue,
            )
            chapterPath.write_text(chapterContent, encoding="utf-8")
            created.append(chapterPath)

    return InitResult(storyDir=storyDir, slug=slug, createdFiles=tuple(created))


def _buildDefaultSiteKdl() -> str:
    """Build a starter site.kdl with sensible defaults and commented optional settings."""
    storiesLit = formatKdlString(DEFAULT_STORIES_DIR_NAME)
    serifLit = formatKdlString(DEFAULT_SERIF_FONT)
    sansLit = formatKdlString(DEFAULT_SANS_FONT)
    monoLit = formatKdlString(DEFAULT_MONO_FONT)
    cssLit = formatKdlString(DEFAULT_CUSTOM_CSS_NAME)
    return textwrap.dedent(
        f"""\
        title "My Fiction Archive"
        subtitle "Original fiction and fanworks."
        author "Your Name"
        base-url "https://example.com/"
        // stories {storiesLit}
        // include-drafts #false
        // local-browsing #true
        // hide-nsfw #true  // hide NSFW works/chapters/sections behind a confirmation dialog (or #false to show normally)
        // import-nsfw {{
        //     ratings Explicit Mature "Not Rated"
        //     warnings "Rape/Non-Con" "Underage Sex" "Graphic Depictions Of Violence"
        //     tags #true
        //     chapters #true
        // }}
        // font-serif {serifLit}    // presets: old-style, transitional, slab-serif, antique, didone (or custom CSS font stack)
        // font-sans {sansLit}  // presets: neogrotesque, system-ui, humanist, geometric-humanist, classical-humanist, industrial, rounded-sans, handwritten
        // font-mono {monoLit}     // presets: mono-code, mono-slab-serif (or custom CSS font stack)
        // css {cssLit} mode=append  // optional custom CSS (auto-loaded if {DEFAULT_CUSTOM_CSS_NAME} exists); mode: append or replace
        """,
    )


def _buildExampleOneShotMd(todayDate: str) -> str:
    """Build an example single-document story with Lorem Ipsum prose and commented optional metadata."""
    dateLit = formatKdlString(todayDate)
    return textwrap.dedent(
        f"""\
        # Example One-Shot

        ```metadata
        fandoms "Original Work"
        categories Gen
        characters "Character A" "Character B"
        relationships "Character A & Character B"
        tags Example One-Shot
        date {dateLit}
        // title "Example One-Shot"
        // author "Your Name"
        // rating "General Audiences"
        // warnings "No Archive Warnings Apply"
        // summary "Optional inline summary (or use a <summary> block below)."
        // notes "Optional top notes (or use a <notes> block below)."
        // endnotes "Optional end notes (or use an <endnotes> block below)."
        // updated {dateLit}
        // published #false
        // nsfw #false
        // complete #true
        ```

        <summary>
        Lorem ipsum dolor sit amet, consectetur adipiscing elit. Sed do eiusmod tempor incididunt ut labore et dolore magna aliqua.
        </summary>

        <notes>
        Ut enim ad minim veniam, quis nostrud exercitation ullamco laboris nisi ut aliquip ex ea commodo consequat.
        </notes>

        Lorem ipsum dolor sit amet, consectetur adipiscing elit, sed do eiusmod tempor incididunt ut labore et dolore magna aliqua. Ut enim ad minim veniam, quis nostrud exercitation ullamco laboris nisi ut aliquip ex ea commodo consequat.

        |Lorem ipsum?>

        <Dolor!|

        |sit amet...>

        Duis aute irure dolor in reprehenderit in voluptate velit esse cillum dolore eu fugiat nulla pariatur. Excepteur sint occaecat cupidatat non proident, sunt in culpa qui officia deserunt mollit anim id est laborum.

        ---

        Curabitur pretium tincidunt lacus. Nulla gravida orci a odio. Nullam varius, turpis et commodo pharetra, est eros bibendum elit, nec luctus magna felis sollicitudin mauris.
        """,
    )


def _buildExampleMultiStoryKdl(todayDate: str) -> str:
    """Build an example multi-chapter story.kdl with defaults and commented optional metadata."""
    dateLit = formatKdlString(todayDate)
    return textwrap.dedent(
        f"""\
        title "Example Multi-Chapter Story"
        fandoms "Original Work"
        categories "F/F"
        characters "Character C" "Character D"
        relationships "Character C/Character D"
        tags Example Multi-Chapter
        summary "Lorem ipsum dolor sit amet, consectetur adipiscing elit. Integer nec odio. Praesent libero."
        // author "Your Name"
        // rating "Teen And Up Audiences"
        // warnings "No Archive Warnings Apply"
        // notes "Optional work-level top notes."
        // endnotes "Optional work-level end notes."
        // date {dateLit}
        // updated {dateLit}
        // published #false
        // nsfw #false
        // complete #false
        // planned-chapters 3
        """,
    )


def _buildExampleNsfwStoryKdl(todayDate: str) -> str:
    """Build an example multi-chapter story.kdl showcasing chapter- and section-level NSFW gating."""
    dateLit = formatKdlString(todayDate)
    return textwrap.dedent(
        f"""\
        title "Example NSFW Story"
        fandoms "Original Work"
        categories Gen
        characters "Character E" "Character F"
        tags Example NSFW
        summary "Demonstrates inline <nsfw> blocks in Chapter 1 and a full NSFW chapter in Chapter 2 (all prose is placeholder Lorem Ipsum)."
        // author "Your Name"
        // rating Mature
        // warnings "No Archive Warnings Apply"
        // notes "Optional work-level top notes."
        // endnotes "Optional work-level end notes."
        // date {dateLit}
        // updated {dateLit}
        // published #false
        // nsfw #true  // uncomment to mark the entire work as NSFW
        // complete #true
        // planned-chapters 2
        """,
    )


def _buildExampleChapterMd(
    chapterNum: int,
    title: str,
    todayDate: str,
    *,
    noteBlock: str,
    prose: str,
    nsfw: bool = False,
) -> str:
    """Build an example multi-chapter Markdown file with commented optional metadata."""
    dateLit = formatKdlString(todayDate)
    titleLit = formatKdlString(title)
    nsfwLine = "nsfw #true" if nsfw else "// nsfw #false"
    header = textwrap.dedent(
        f"""\
        # {title}

        ```metadata
        chapter {chapterNum}
        date {dateLit}
        {nsfwLine}
        // title {titleLit}
        // published #false
        // summary "Optional chapter summary (or use a <summary> block)."
        // notes "Optional chapter top notes (or use a <notes> block)."
        // endnotes "Optional chapter end notes (or use an <endnotes> block)."
        // fandoms "Chapter-Specific Fandom"
        // categories Gen
        // characters "Extra Character"
        // relationships "Extra Character/Another Character"
        // tags "Chapter-Specific Tag"
        ```
        """,
    )
    return f"{header}\n{noteBlock.strip()}\n\n{prose.strip()}\n"


def initSite(targetDir: Path) -> SiteInitResult:
    """Initialize a brand-new ficgen archive in an empty directory with site.kdl and example stories."""
    if targetDir.exists():
        if not targetDir.is_dir():
            msg = f"Cannot initialize ficgen archive: path exists and is not a directory: {targetDir}"
            raise StoryParseError(msg)
        if any(targetDir.iterdir()):
            msg = f"Cannot initialize ficgen archive: directory is not empty: {targetDir}"
            raise StoryParseError(msg)
    else:
        targetDir.mkdir(parents=True, exist_ok=False)

    todayDate = defaultTodayDate()
    created: list[Path] = []

    configPath = targetDir / "site.kdl"
    configPath.write_text(_buildDefaultSiteKdl(), encoding="utf-8")
    created.append(configPath)

    storiesDir = targetDir / DEFAULT_STORIES_DIR_NAME
    oneShotDir = storiesDir / "example-one-shot"
    oneShotDir.mkdir(parents=True, exist_ok=False)
    oneShotPath = oneShotDir / "index.md"
    oneShotPath.write_text(_buildExampleOneShotMd(todayDate), encoding="utf-8")
    created.append(oneShotPath)

    multiDir = storiesDir / "example-multi-chapter"
    multiDir.mkdir(parents=True, exist_ok=False)
    storyKdlPath = multiDir / "story.kdl"
    storyKdlPath.write_text(_buildExampleMultiStoryKdl(todayDate), encoding="utf-8")
    created.append(storyKdlPath)

    ch1Path = multiDir / "ch1.md"
    ch1Path.write_text(
        _buildExampleChapterMd(
            1,
            "Lorem Ipsum",
            todayDate,
            noteBlock=textwrap.dedent(
                """\
                <notes>
                Sed cursus ante dapibus diam. Sed nisi. Nulla quis sem at nibh elementum imperdiet.
                </notes>
                """,
            ),
            prose=textwrap.dedent(
                """\
                Lorem ipsum dolor sit amet, consectetur adipiscing elit. Integer nec odio. Praesent libero. Sed cursus ante dapibus diam. Sed nisi. Nulla quis sem at nibh elementum imperdiet.

                Duis sagittis ipsum. Praesent mauris. Fusce nec tellus sed augue semper porta. Mauris massa. Vestibulum lacinia arcu eget nulla.
                """,
            ),
        ),
        encoding="utf-8",
    )
    created.append(ch1Path)

    ch2Path = multiDir / "ch2.md"
    ch2Path.write_text(
        _buildExampleChapterMd(
            2,
            "Dolor Sit Amet",
            todayDate,
            noteBlock=textwrap.dedent(
                """\
                <endnotes>
                Class aptent taciti sociosqu ad litora torquent per conubia nostra, per inceptos himenaeos.
                </endnotes>
                """,
            ),
            prose=textwrap.dedent(
                """\
                Class aptent taciti sociosqu ad litora torquent per conubia nostra, per inceptos himenaeos. Curabitur sodales ligula in libero. Sed dignissim lacinia nunc.

                Curabitur tortor. Pellentesque nibh. Aenean quam. In scelerisque sem at dolor. Maecenas mattis. Sed convallis tristique sem.
                """,
            ),
        ),
        encoding="utf-8",
    )
    created.append(ch2Path)

    nsfwDir = storiesDir / "example-nsfw"
    nsfwDir.mkdir(parents=True, exist_ok=False)
    nsfwStoryKdlPath = nsfwDir / "story.kdl"
    nsfwStoryKdlPath.write_text(_buildExampleNsfwStoryKdl(todayDate), encoding="utf-8")
    created.append(nsfwStoryKdlPath)

    nsfwCh1Path = nsfwDir / "ch1.md"
    nsfwCh1Path.write_text(
        _buildExampleChapterMd(
            1,
            "Inline NSFW Sections",
            todayDate,
            noteBlock=textwrap.dedent(
                """\
                <notes>
                This chapter is SFW overall, with two placeholder `<nsfw>` sections inside the prose.
                </notes>
                """,
            ),
            prose=textwrap.dedent(
                """\
                Lorem ipsum dolor sit amet, consectetur adipiscing elit. Integer nec odio. Praesent libero. Sed cursus ante dapibus diam.

                <nsfw>
                Sed nisi. Nulla quis sem at nibh elementum imperdiet. Duis sagittis ipsum. Praesent mauris. Fusce nec tellus sed augue semper porta.
                </nsfw>

                Mauris massa. Vestibulum lacinia arcu eget nulla. Class aptent taciti sociosqu ad litora torquent per conubia nostra.

                <nsfw reason="Example content warning">
                Curabitur sodales ligula in libero. Sed dignissim lacinia nunc. Curabitur tortor. Pellentesque nibh.
                </nsfw>

                Aenean quam. In scelerisque sem at dolor. Maecenas mattis. Sed convallis tristique sem.
                """,
            ),
        ),
        encoding="utf-8",
    )
    created.append(nsfwCh1Path)

    nsfwCh2Path = nsfwDir / "ch2.md"
    nsfwCh2Path.write_text(
        _buildExampleChapterMd(
            2,
            "Full NSFW Chapter",
            todayDate,
            nsfw=True,
            noteBlock=textwrap.dedent(
                """\
                <notes>
                This entire chapter is marked `nsfw #true` in its KDL metadata block.
                </notes>
                """,
            ),
            prose=textwrap.dedent(
                """\
                Proin ut ligula vel nunc egestas porttitor. Morbi lectus risus, iaculis vel, suscipit quis, luctus non, massa. Fusce ac turpis quis ligula lacinia aliquet.

                Mauris ipsum. Nulla metus metus, ullamcorper vel, tincidunt sed, euismod in, nibh. Quisque volutpat condimentum velit.
                """,
            ),
        ),
        encoding="utf-8",
    )
    created.append(nsfwCh2Path)

    return SiteInitResult(
        siteDir=targetDir,
        configPath=configPath,
        storiesDir=storiesDir,
        createdFiles=tuple(created),
    )
