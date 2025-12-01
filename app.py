
import json
import re
import streamlit as st
import google.generativeai as genai

# ==========================================================
# 0. GEMINI CONFIG
# ==========================================================

# ✅ For deployment, use:
# genai.configure(api_key=st.secrets["GEMINI_API_KEY"])

# ⚠ For local testing only, put your key here:
genai.configure(api_key="AIzaSyAClfpN41HnpTlfngGzoeNXxQlizw0ot_A")   # <-- replace with your key


# ==========================================================
# 1. HANDWRITTEN BACKEND (your code)
# ==========================================================

def extract_text_from_file_with_gemini(file_path: str) -> str:
    """
    Uses Gemini 1.5 Pro / 2.x to extract visible text from a PDF/image.
    Mainly for debugging to see what OCR sees.
    """
    print(f"📤 Uploading file to Gemini for TEXT extraction: {file_path}")
    uploaded = genai.upload_file(file_path)

    model = genai.GenerativeModel("gemini-2.5-flash-lite")

    print("📄 Asking Gemini to extract plain visible text...")
    resp = model.generate_content([
        uploaded,
        (
            "Extract ALL visible text from this document (every page). "
            "Return ONLY the plain text, no explanation, no metadata."
        ),
    ])

    text = (resp.text or "").strip()
    return text


def extract_json_auto_from_handwritten_form(file_path: str) -> dict:
    """
    Main function for handwritten version with auto field detection.
    It is robust to Gemini adding some extra text around JSON.
    """
    print(f"📤 Uploading file to Gemini for AUTO-JSON extraction: {file_path}")
    uploaded = genai.upload_file(file_path)

    model = genai.GenerativeModel("gemini-2.5-flash-lite")

    print("🧠 Asking Gemini to understand the form and output JSON...")
    resp = model.generate_content([
        uploaded,
        """
        You are given a scanned, filled form (may contain handwriting).

        Your task:

        1. Read all printed field labels / questions and the handwritten
           or typed values filled in by the user.

        2. Infer a clear, short, snake_case key name for each field
           (for example: "taxpayer_last_name", "taxpayer_ssn",
           "present_address", "filing_status", "wages", "taxable_interest",
           "total_income", etc. for an income-tax form).

        3. Create ONE JSON object where:
             - each key is such an inferred snake_case field name;
             - each value is the corresponding answer as text
               (or number as string);
             - tables (like dependents) are represented as a list of
               objects, e.g. "dependents": [ { ... }, ... ].

        4. IMPORTANT FORMAT RULES:
             - OUTPUT MUST BE VALID JSON.
             - The FIRST non-whitespace character must be '{'.
             - The LAST non-whitespace character must be '}'.
             - Do NOT include any explanation, commentary, or backticks.
             - Do NOT wrap the JSON in markdown fences.
        """
    ])

    raw = (resp.text or "").strip()

    print("\n🔍 Raw output from Gemini (first 1000 chars):\n")
    print(raw[:1000])
    print("\n------ end of preview ------\n")

    # Try direct JSON parse first
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        print("⚠️ Direct json.loads() failed, trying to extract JSON substring...")

    # Try to extract the JSON between the first '{' and last '}'
    match = re.search(r'\{.*\}', raw, flags=re.DOTALL)
    if not match:
        print("❌ Could not find JSON object in Gemini output.")
        return {}

    json_str = match.group(0)

    try:
        data = json.loads(json_str)
        return data
    except json.JSONDecodeError as e:
        print("❌ Still could not parse JSON. Error:")
        print(e)
        print("\nJSON string that failed:\n", json_str[:1000], "\n...")
        return {}


def save_to_json(data: dict, filename: str):
    """Save the Python dict as a pretty-printed JSON file."""
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)
    print(f"💾 Saved JSON to: {filename}")


# ==========================================================
# 2. TYPEWRITTEN BACKEND (your code)
# ==========================================================

def extract_text_from_pdf_with_gemini(pdf_path):
    print("📤 Uploading PDF to Gemini...")
    uploaded_file = genai.upload_file(pdf_path)

    print("📄 Extracting text .....")
    model = genai.GenerativeModel("gemini-2.5-flash-lite")

    response = model.generate_content(
        [
            uploaded_file,
            "Extract **all visible text** from each page of this PDF clearly. "
            "Return ONLY the text. No explanation, no metadata."
        ]
    )

    return response.text or ""


field_map = {
    "1. Name of the Applicant": "applicant_name",
    "2. Details of Employment": "employment_details",
    "3. Educational Qualifications": "educational_qualifications",
    "4. Married/Unmarried": "marital_status",
    "No. of dependants": "num_dependants",
    "5. Period for which the Study Leave is required": "study_leave_period",
    "6. Purpose for which Study Leave is required": "study_leave_purpose",
    "7. University /Institution to be joined": "university_details",
    "8. Copies of documents showing admission": "admission_documents_info",
    "9. (a) The nature and amount of scholarship": "scholarship_details",
    "9. (b) If any scholarship": "govt_approval_for_foreign_aid",
    "10. Whether Study Leave was granted previously": "previous_study_leave_details",
    "11. Whether any extra-Ordinary Leave was granted previously": "previous_eol_details",
    "12. State how the proposed": "relevance_to_duties",
    "13. Any other information": "other_information"
}


def parse_study_leave_form(extracted_text):
    # Split into clean non-empty lines
    lines = [line.strip() for line in extracted_text.splitlines() if line.strip()]

    field_values = {}

    # Sort labels so longer ones match first
    sorted_labels = sorted(field_map.keys(), key=len, reverse=True)

    for i, line in enumerate(lines):
        for label in sorted_labels:
            if label in line:
                key = field_map[label]

                value_lines = []
                j = i + 1

                # Capture text until next label appears
                while j < len(lines) and not any(lb in lines[j] for lb in sorted_labels):
                    value_lines.append(lines[j])
                    j += 1

                value = " ".join(value_lines).strip()
                field_values[key] = value

    return field_values


def save_typewritten_json(data, filename="study_leave_output.json"):
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)
    print("💾 Saved JSON to:", filename)


# ==========================================================
# 3. STREAMLIT UI (ONE APP FOR BOTH)
# ==========================================================

TYPEWRITTEN_PDF_PATH = "LeaveForm_Study.pdf"
HANDWRITTEN_PDF_PATH = "sample_input.pdf"


def main():
    st.title("📑 Document Form Extraction – Typewritten & Handwritten")
    st.write(
        "This app runs on **pre-loaded PDFs** in the project folder.\n\n"
        "- Typewritten: `LeaveForm_Study.pdf`\n"
        "- Handwritten: `sample_input.pdf`"
    )

    mode = st.radio(
        "Choose form type:",
        ["Typewritten (Study Leave Form)", "Handwritten (Sample Form)"]
    )

    show_ocr_debug = st.checkbox("Show OCR text preview (debug, optional)")

    if mode.startswith("Typewritten"):
        st.info(f"Using typewritten PDF: `{TYPEWRITTEN_PDF_PATH}`")

        if st.button("Run Typewritten Extraction"):
            with st.spinner("Extracting text from typewritten PDF using Gemini..."):
                text = extract_text_from_pdf_with_gemini(TYPEWRITTEN_PDF_PATH)

                if not text.strip():
                    st.error("❌ ERROR: Gemini returned no text. Check your API key or PDF file.")
                    return

                if show_ocr_debug:
                    st.subheader("🔍 OCR Text Preview (first 1500 chars)")
                    st.text(text[:1500])

                parsed = parse_study_leave_form(text)

            st.success("✅ Typewritten extraction completed!")
            st.subheader("📦 Parsed JSON Output")
            st.json(parsed)

            json_bytes = json.dumps(parsed, indent=4, ensure_ascii=False).encode("utf-8")
            st.download_button(
                "⬇ Download Typewritten JSON",
                data=json_bytes,
                file_name="typewritten_form_output.json",
                mime="application/json"
            )

    else:
        st.info(f"Using handwritten/scanned PDF: `{HANDWRITTEN_PDF_PATH}`")

        if st.button("Run Handwritten Extraction"):
            if show_ocr_debug:
                with st.spinner("Extracting raw text from handwritten PDF..."):
                    text = extract_text_from_file_with_gemini(HANDWRITTEN_PDF_PATH)
                st.subheader("🔍 OCR Text Preview (first 1500 chars)")
                st.text(text[:1500])

            with st.spinner("Extracting auto JSON from handwritten form using Gemini..."):
                data = extract_json_auto_from_handwritten_form(HANDWRITTEN_PDF_PATH)

            if not data:
                st.error("❌ No valid JSON produced. Check console logs / raw output.")
                return

            st.success("✅ Handwritten extraction completed!")
            st.subheader("📦 Auto-detected JSON Output")
            st.json(data)

            json_bytes = json.dumps(data, indent=4, ensure_ascii=False).encode("utf-8")
            st.download_button(
                "⬇ Download Handwritten JSON",
                data=json_bytes,
                file_name="handwritten_form_output.json",
                mime="application/json"
            )


if __name__ == "__main__":
    main()
