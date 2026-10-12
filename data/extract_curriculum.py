import re
from pathlib import Path

import pandas as pd
import pdfplumber

PDF_PATH = "input_files/matriz_curricular_202301-g010.pdf"
COURSES_OUTPUT = "output_files/courses.csv"
RELATIONS_OUTPUT = "output_files/curriculum_relations.csv"

REQUIRED_SECTION_TITLE = "Disciplinas Obrigatórias"
ELECTIVE_SECTION_TITLE = "Subgrupo de Disciplinas Eletivas"

COLUMNS = [
    "course_code",
    "course_name",
    "recommended_semester",
    "credits",
    "theoretical_hours",
    "practical_hours",
    "minimum_percentage",
    "strong_prerequisite",
    "minimum_prerequisite",
    "corequisite",
]

COURSE_CODE_PATTERN = re.compile(r"^[A-Z]{2,4}\d{3,4}$")


def clean_text(value):
    """Normalize text extracted from PDF cells."""
    if value is None:
        return ""

    value = re.sub(r"\s+", " ", str(value)).strip()
    return "" if value == "-" else value


def extract_required_courses(pdf_path: Path) -> pd.DataFrame:
    """
    Extract only the required-course section from the curriculum PDF.

    The function searches for the "Disciplinas Obrigatórias" heading and
    stops extraction when the "Subgrupo de Disciplinas Eletivas" heading
    is reached. This avoids depending on fixed page numbers.
    """
    records = []
    required_section_started = False

    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            required_matches = page.search(REQUIRED_SECTION_TITLE)
            elective_matches = page.search(ELECTIVE_SECTION_TITLE)

            # Ignore pages before the required-course section begins.
            if not required_section_started:
                if not required_matches:
                    continue
                required_section_started = True

            # Start below the required-course heading when it appears.
            top = required_matches[0]["bottom"] if required_matches else 0

            # Stop before the elective-course section when it appears.
            bottom = (
                elective_matches[0]["top"]
                if elective_matches
                else page.height
            )

            if bottom <= top:
                continue

            section_area = page.crop(
                (0, top, page.width, bottom)
            )

            for table in section_area.extract_tables():
                for row in table:
                    if not row:
                        continue

                    course_code = clean_text(row[0])

                    # Keep only actual course rows.
                    if not COURSE_CODE_PATTERN.fullmatch(course_code):
                        continue

                    # The curriculum course table contains 10 columns.
                    if len(row) < 10:
                        continue

                    record = {
                        column: clean_text(value)
                        for column, value in zip(COLUMNS, row[:10])
                    }
                    records.append(record)

            # Once the elective section is found, there are no more
            # required courses to extract.
            if elective_matches:
                break

    if not required_section_started:
        raise ValueError(
            f'Section "{REQUIRED_SECTION_TITLE}" was not found in the PDF.'
        )

    df = pd.DataFrame(records)

    if df.empty:
        return df

    # Normalize semester values such as "1º" -> 1.
    df["recommended_semester"] = (
        df["recommended_semester"]
        .str.replace("º", "", regex=False)
        .str.replace("°", "", regex=False)
    )

    numeric_columns = [
        "recommended_semester",
        "credits",
        "theoretical_hours",
        "practical_hours",
        "minimum_percentage",
    ]

    for column in numeric_columns:
        df[column] = pd.to_numeric(
            df[column],
            errors="coerce"
        ).astype("Int64")

    df["total_hours"] = (
        df["theoretical_hours"].fillna(0)
        + df["practical_hours"].fillna(0)
    )

    # Prevent accidental duplicates.
    df = df.drop_duplicates(
        subset="course_code"
    ).reset_index(drop=True)

    return df


def split_course_codes(cell: str):
    """Convert a cell such as 'GMM102, GMM104' into a list of course codes."""
    if not cell:
        return []

    course_codes = []

    for part in cell.split(","):
        course_code = part.strip()

        if COURSE_CODE_PATTERN.fullmatch(course_code):
            course_codes.append(course_code)

    return course_codes


def build_curriculum_relations(df: pd.DataFrame) -> pd.DataFrame:
    """Convert prerequisite/corequisite columns into one relation per row."""
    relation_columns = {
        "strong_prerequisite": "strong_prerequisite",
        "minimum_prerequisite": "minimum_prerequisite",
        "corequisite": "corequisite",
    }

    relations = []

    for _, course in df.iterrows():
        for column, relation_type in relation_columns.items():
            for requirement_code in split_course_codes(course[column]):
                relations.append(
                    {
                        "course_code": course["course_code"],
                        "requirement_code": requirement_code,
                        "relation_type": relation_type,
                    }
                )

    return (
        pd.DataFrame(relations)
        .drop_duplicates()
        .reset_index(drop=True)
    )


def validate_data(courses: pd.DataFrame, relations: pd.DataFrame):
    """Print basic validation information about the extracted dataset."""
    course_codes = set(courses["course_code"])

    print(f"Required courses extracted: {len(courses)}")

    print("\nCourses by recommended semester:")
    print(
        courses.groupby("recommended_semester")["course_code"]
        .count()
        .to_string()
    )

    print(f"\nCurriculum relations extracted: {len(relations)}")

    external_requirements = (
        sorted(set(relations["requirement_code"]) - course_codes)
        if not relations.empty
        else []
    )

    if external_requirements:
        print(
            "\nRequirements not found among the "
            "extracted required courses:"
        )
        print(", ".join(external_requirements))
    else:
        print(
            "\nAll requirements belong to the "
            "extracted required-course list."
        )


def main():
    courses = extract_required_courses(PDF_PATH)
    relations = build_curriculum_relations(courses)

    Path(COURSES_OUTPUT).parent.mkdir(parents=True, exist_ok=True)
    Path(RELATIONS_OUTPUT).parent.mkdir(parents=True, exist_ok=True)

    courses.to_csv(
        COURSES_OUTPUT,
        index=False,
        encoding="utf-8-sig",
    )

    relations.to_csv(
        RELATIONS_OUTPUT,
        index=False,
        encoding="utf-8-sig",
    )

    validate_data(courses, relations)

    print(
        f"\nGenerated files: {COURSES_OUTPUT} "
        f"and {RELATIONS_OUTPUT}"
    )


if __name__ == "__main__":
    main()
