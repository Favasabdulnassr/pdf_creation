from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.pdfgen import canvas
from io import BytesIO
from datetime import datetime
from django.http import HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
import json
import logging
import re

logger = logging.getLogger(__name__)

class MedicalHistoryPDFGenerator:
    """Generate Medical History PDF with Dynamic Data Mapping, handling lists and specific keys."""
    
    def __init__(self, data):
        self.data = data
        self.buffer = BytesIO()
        self.width, self.height = letter
        self.left_margin = 50
        self.right_margin = 50
        self.top_margin = 50
        self.bottom_margin = 50
        self.line_height = 14
        self.current_y = self.height - self.top_margin
        
        # Mapping category item names to their list keys in the payload
        self.category_map = {
            "cardiovascular": "Cardiovascular Problems",
            "respiratory": "Respiratory Problems",
            "endocrinology": "Endocrinology Problems",
            "hematologic": "Hematologic/Lymphatic Problems",
            "viral": "Viral Infections",
            "musculoskeletal": "Musculoskeletal Problems",
            "neurological": "Neurological Problems",
            "gastrointestinal": "Gastrointestinal",
            "cancer": "Cancer",
            "allergies": "Medical Allergies",
        }

    def _format_date(self, date_str):
        """Format date string to match PDF format"""
        if not date_str:
            return "-"
        try:
            # Handle standard ISO format
            date_obj = datetime.fromisoformat(str(date_str).replace('Z', '+00:00'))
            day = date_obj.day
            suffix = 'th' if 11 <= day <= 13 else {1: 'st', 2: 'nd', 3: 'rd'}.get(day % 10, 'th')
            return date_obj.strftime(f"%B {day}{suffix} %Y")
        except:
            return str(date_str)

    def _normalize_key(self, text):
        """
        Converts display text to a clean, usable JSON key (snake_case).
        Removes special characters, parentheses, and question marks.
        """
        text = text.lower().strip()
        text = re.sub(r'[\?\.]', '', text) # Remove ? and .
        text = re.sub(r'\([^)]*\)', '', text) # Remove (content)
        text = re.sub(r'[^a-z0-9]', '_', text) # Replace symbols with _
        text = re.sub(r'_+', '_', text) # Remove double underscores
        return text.strip('_')

    def _resolve_answer(self, item_text, category_key=None):
        """
        Look up the answer in the payload, handling boolean, list, or direct string values.
        """
        # 1. Try to find the answer by the exact question text
        key = item_text
        val = self.data.get(key)
        
        # 2. If not found, try to find it by the normalized key
        if val is None or val == "":
            key = self._normalize_key(item_text)
            for k, v in self.data.items():
                if self._normalize_key(k) == key:
                    val = v
                    break

        # 3. If still not found, check if it's a specific condition item inside a category list
        if (val is None or val == "") and category_key:
            category_list = self.data.get(category_key, [])
            if isinstance(category_list, list) and item_text in category_list:
                return "Yes" # Condition was selected in the list

        if val is None or val == "":
            return "-"
        
        # 4. Handle Booleans, Strings, and Lists
        if isinstance(val, bool):
            return "Yes" if val else "No"
        
        if isinstance(val, list):
            return ", ".join(str(i) for i in val) if val else "-"

        # 5. Handle strings like "Yes"/"No" or other text responses
        return str(val) if str(val).strip() else "-"

    def _draw_text(self, c, text, x, y, font="Helvetica", size=10):
        c.setFont(font, size)
        c.drawString(x, y, text)
    
    CHAR_WIDTH_APPROX = 5.5
    def _get_text_width(self, text):
        """Approximates the width of the text string for Helvetica 10pt."""
        return len(str(text)) * self.CHAR_WIDTH_APPROX

    def _draw_inline_answer(self, c, item_text, start_x, y, category_key=None):
        """
        Draws the answer INLINE, starting immediately after the item_text.
        """
        answer = self._resolve_answer(item_text, category_key)
        
        # 1. Draw the Question Text
        self._draw_text(c, item_text, start_x, y, "Helvetica", 10)

        # 2. Calculate the Answer Start Position
        # Add the question length to the starting X, plus a small gap (e.g., 10 points)
        gap = 10
        answer_x_start = start_x + self._get_text_width(item_text) + gap
        
        # 3. Draw the Answer in Bold
        self._draw_text(c, answer, answer_x_start, y, "Helvetica-Bold", 10)


    def _draw_page_1(self, c):
        y = self.height - self.top_margin
        
        # --- PATIENT INFO ---
        first_name = self.data.get('first_name', '')
        last_name = self.data.get('last_name', '')
        dob = self._format_date(self.data.get('date_of_birth', ''))
        
        self._draw_text(c, f"Patients First Name: {first_name}   Patients Last Name: {last_name}", self.left_margin, y, "Helvetica", 10)
        y -= self.line_height
        self._draw_text(c, f"Patients Date of birth: {dob}", self.left_margin, y, "Helvetica", 10)
        y -= self.line_height * 2
        
        # --- General Questions ---
        # Note: The descriptive text remains on its own line
        self._draw_text(c, "Are you the patient, or are you filling out the forms for them?", self.left_margin, y, "Helvetica", 10)
        y -= self.line_height
        
        # Q1a: I am the Patient: (Drawn INLINE)
        q1a = "I am the Patient:"
        self._draw_inline_answer(c, q1a, self.left_margin, y, "Are you the patient?") 
        y -= self.line_height * 1.5

        # Q1b: I am filling out for the patient/Name: (Drawn INLINE)
        q1b = "I am filling out for the patient/Name:"
        self._draw_inline_answer(c, q1b, self.left_margin, y, "who is filling the form?")
        y -= self.line_height * 1.5

        q1c = "Are you under the care of a physician?"
        self._draw_inline_answer(c, q1c, self.left_margin, y, "who is filling the form?")
        y -= self.line_height * 1.5

        q1d = "Have you had any serious illness, operation, or hospitalization in the past 5 years?"
        self._draw_inline_answer(c, q1d, self.left_margin, y, "who is filling the form?")
        y -= self.line_height * 1.5
        
        # --- Medical Questions Header ---
        self._draw_text(c, "Medical Questions:", self.left_margin, y, "Helvetica-Bold", 11)
        y -= self.line_height * 1.5
        
        medical_questions = [
            "Are you in good health?",
            "Date of last exam", 
            "Have you had a transplant operation that has depressed your immune system?",
            "Do you smoke or chew tobacco?",
            "Have you had Heart Surgery?",
            "Are you under the care of an MD?",
            "Are you taking or have you ever taken bisphosphonates? (Fosamax or Actonel for Osteoporosis, chemotherapy, etc.)",
            "Do you have any diseases/problems you think we should know about?",
            "When was your last Dental Exam and Cleaning?", 
            "Do you like your Smile?",
            "What would you change if you could? ",
        ]

        for q in medical_questions:
            # We must handle date formatting separately for explicit control
            if "Date of last exam" in q or "Dental Exam and Cleaning" in q:
                answer = self._format_date(self.data.get(q, self.data.get(self._normalize_key(q))))
                
                self._draw_text(c, q, self.left_margin, y, "Helvetica", 10)
                
                # Calculate X position for the date answer
                answer_x_start = self.left_margin + self._get_text_width(q) + 10
                self._draw_text(c, answer, answer_x_start, y, "Helvetica-Bold", 10)
            else:
                self._draw_inline_answer(c, q, self.left_margin, y)
                
            y -= self.line_height * 1.5
            
        self._draw_text(c, "View Document 1/5", self.left_margin, 30, "Helvetica", 10)

    # --- Pages 2, 3, 4, 5 need to be updated similarly ---

    def _draw_page_2(self, c):
        y = self.height - self.top_margin
        
        # --- Medications ---
        self._draw_text(c, "Medications:", self.left_margin, y, "Helvetica-Bold", 11)
        y -= self.line_height * 1.5
        
        med_questions = [
            "Are you taking or have you recently taken any prescription or over-the-counter medicine(s)?",
            "Have you ever in the past, or are you now taking any medications for Osteopenia/Osteoporosis or Bone Disease?"
        ]

        for q in med_questions:
            self._draw_inline_answer(c, q, self.left_margin, y)
            y -= self.line_height * 1.5

        # --- Cardiovascular ---
        title = "Cardiovascular:"
        key = self.category_map.get("cardiovascular")
        self._draw_text(c, title, self.left_margin, y, "Helvetica-Bold", 11)
        y -= self.line_height * 1.2
        
        cardiovascular_items = [
            "Angina (Chest Pain)", "Artificial Heart Valve", "Heart Conditions",
            "Heart Surgery", "High/Low Blood Pressure", "Mitral Valve Prolapse",
            "Pacemaker", "Rheumatic Fever", "Scarlet Fever", "Stroke"
        ]
        
        for item in cardiovascular_items:
            self._draw_inline_answer(c, item, self.left_margin, y, key)
            y -= self.line_height * 1.2

        y -= self.line_height * 0.5
        
        # --- Respiratory Problems ---
        title = "Respiratory Problems:"
        key = self.category_map.get("respiratory")
        self._draw_text(c, title, self.left_margin, y, "Helvetica-Bold", 11)
        y -= self.line_height * 1.2
        
        respiratory_items = [
            "Sinus Problems", "Sleep Apnea", "Tuberculosis",
            "Respiratory Asthma", "Emphysema"
        ]
        
        for item in respiratory_items:
            self._draw_inline_answer(c, item, self.left_margin, y, key)
            y -= self.line_height * 1.2
            
        self._draw_text(c, "View Document 2/5", self.left_margin, 30, "Helvetica", 10)


    def _draw_page_3(self, c):
        y = self.height - self.top_margin
        
        categories = [
            ("Endocrinology:", "endocrinology", [
                "Diabetes", "Hepatitis", "Jaundice",
                "Kidney Disease", "Liver Disease", "Thyroid Disease"
            ]),
            ("Hematologic/Lymphatic:", "hematologic", [
                "Anemia", "Blood Disorders", "Bruise Easily", "Excessive Bleeding"
            ]),
            ("Viral Infections:", "viral", [
                "AIDS", "HIV Positive", "HPV"
            ]),
            ("Musculoskeletal:", "musculoskeletal", [
                "Arthritis", "Artificial Joints", "Jaw Joint Pain", "Rheumatoid Arthritis"
            ])
        ]

        for title, map_key, items in categories:
            key = self.category_map.get(map_key)
            self._draw_text(c, title, self.left_margin, y, "Helvetica-Bold", 11)
            y -= self.line_height * 1.2
            
            for item in items:
                self._draw_inline_answer(c, item, self.left_margin, y, key)
                y -= self.line_height * 1.2
            
            y -= self.line_height * 0.5
            
        self._draw_text(c, "View Document 3/5", self.left_margin, 30, "Helvetica", 10)


    def _draw_page_4(self, c):
        y = self.height - self.top_margin
        
        categories = [
            ("Neurological:", "neurological", [
                "Anxiety", "Depression", "Dizziness",
                "Drug/Alcohol Addiction", "Fainting Seizures", "Psychiatric Illness"
            ]),
            ("Gastrointestinal:", "gastrointestinal", [
                "Ulcers (Stomach)", "Gastrointestinal Disease"
            ]),
            ("Cancer:", "cancer", [
                "Chemotherapy", "Radiation Therapy"
            ])
        ]

        for title, map_key, items in categories:
            key = self.category_map.get(map_key)
            self._draw_text(c, title, self.left_margin, y, "Helvetica-Bold", 11)
            y -= self.line_height * 1.2
            
            for item in items:
                self._draw_inline_answer(c, item, self.left_margin, y, key)
                y -= self.line_height * 1.2
            
            y -= self.line_height * 0.5

        # --- Other Conditions ---
        self._draw_inline_answer(c, "Please list any other medical conditions not listed above:", self.left_margin, y)
        y -= self.line_height * 1.5

        # --- Medical Allergies ---
        title = "Please select any Medical Allergies:"
        key = self.category_map.get("allergies")
        self._draw_text(c, title, self.left_margin, y, "Helvetica-Bold", 11)
        y -= self.line_height * 1.2
        
        allergy_items = [
            "Antibiotics: (Penicillin/Amoxicillin /Clindamycin)",
            "Opioids: (Percocet, Oxycodone, Tylenol 3) ",
            "Latex ",
            "Local Anesthetics ",
            "NSAIDs",
            "Other",
        ]

        for item in allergy_items:
            self._draw_inline_answer(c, item, self.left_margin, y, key)
            y -= self.line_height * 1.2
            
        self._draw_inline_answer(c, "Additional Comments on Allergies", self.left_margin, y)
        y -= self.line_height * 1.5
        
        self._draw_text(c, "View Document 4/5", self.left_margin, 30, "Helvetica", 10)


    def _draw_page_5(self, c):
        y = self.height - self.top_margin
        
        # --- Women Only section ---
        self._draw_text(c, "For Women Only:", self.left_margin, y, "Helvetica-Bold", 11)
        y -= self.line_height * 1.5
        
        women_items = [
            "Are you taking birth control pills?",
            "Are you nursing/breastfeeding?",
            "Are you pregnant?",
            "Is there a possibility of pregnancy?"
        ]
        
        for item in women_items:
            self._draw_inline_answer(c, item, self.left_margin, y)
            y -= self.line_height * 1.5
            
        y -= self.line_height
        
        # ... (Legal Note and Signatures sections remain the same)
        note_text = [
            "NOTE: Antibiotics (such as penicillin) may alter the effect of birth control pills. Consult your",
            "physician/gynecologist for assistance regarding additional methods of birth control.",
            "To the best of my knowledge, the questions on this form have been accurately answered. I",
            "understand that providing incorrect information can be dangerous to my (or the patient`s)",
            "health. It is my responsibility to inform the dental office of any changes in my medical status."
        ]
        
        for line in note_text:
            self._draw_text(c, line, self.left_margin, y, "Helvetica", 9)
            y -= self.line_height * 0.9

        y -= self.line_height * 2
        
        # --- Signatures ---
        full_name = self.data.get('full_name', '')
        date_signed = self._format_date(self.data.get('Signature - Date'))
        
        # Signature block 1
        self._draw_text(c, "Signature", self.left_margin, y, "Helvetica", 10)
        self._draw_text(c, full_name, self.left_margin, y - self.line_height, "Helvetica-Bold", 10)
        self._draw_text(c, date_signed, self.left_margin, y - self.line_height * 2, "Helvetica-Bold", 10)
        
        # Signature block 2 (for alignment/historical format, if needed)
        self._draw_text(c, "Signature", self.left_margin + 140, y, "Helvetica", 10)
        self._draw_text(c, date_signed, self.left_margin + 140, y - self.line_height * 2, "Helvetica-Bold", 10)
            
        self._draw_text(c, "View Document 5/5", self.left_margin, 30, "Helvetica", 10)

# ... (generate and generate_medical_history_pdf function definitions remain the same)

    def generate(self):
        c = canvas.Canvas(self.buffer, pagesize=letter)
        self._draw_page_1(c)
        c.showPage()
        self._draw_page_2(c)
        c.showPage()
        self._draw_page_3(c)
        c.showPage()
        self._draw_page_4(c)
        c.showPage()
        self._draw_page_5(c)
        c.save()
        pdf_data = self.buffer.getvalue()
        self.buffer.close()
        return pdf_data


@csrf_exempt
@require_http_methods(["POST"])
def generate_medical_history_pdf(request):
    """
    Single API endpoint that receives webhook and generates PDF
    
    Endpoint: POST /api/generate-medical-history-pdf/
    """
    try:
        webhook_data = json.loads(request.body)
        
        logger.info(f"Received webhook for contact: {webhook_data.get('contact_id', 'unknown')}")
        
        pdf_generator = MedicalHistoryPDFGenerator(webhook_data)
        pdf_data = pdf_generator.generate()
        
        response = HttpResponse(pdf_data, content_type='application/pdf')
        
        patient_name = webhook_data.get('full_name', 'patient').replace(' ', '_')
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f"medical_history_{patient_name}_{timestamp}.pdf"
        
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        
        logger.info(f"Successfully generated PDF: {filename}")
        
        return response
        
    except json.JSONDecodeError as e:
        logger.error(f"Invalid JSON in request body: {str(e)}")
        return JsonResponse({
            "error": "Invalid JSON format",
            "message": str(e)
        }, status=400)
        
    except Exception as e:
        logger.error(f"Error generating PDF: {str(e)}", exc_info=True)
        return JsonResponse({
            "error": "Failed to generate PDF",
            "message": str(e)
        }, status=500)