// A real-world wrong submission: code for a different assignment (IT Helpdesk).
// The grader must give it 0 with the "Wrong file submitted" comment.
#include <iostream>
#include <iomanip>
using namespace std;

int main()
{
    const char name[] = "Test Student";
    const char studentID[] = "BC123456789";
    int idNumber = 123456789;   // numeric part of ID

    cout << "Student Name: " << name << endl;
    cout << "Student ID  : " << studentID << endl << endl;

    int d2 = (idNumber / 10000000) % 10;
    int d4 = (idNumber / 100000) % 10;
    int d5 = (idNumber / 10000) % 10;
    int d6 = (idNumber / 1000) % 10;
    int d8 = (idNumber / 10) % 10;

    cout << "Extracted digits: " << d2 << ", " << d4 << ", "
         << d5 << ", " << d6 << ", " << d8 << endl << endl;

    int network = d2, lab = d4, lms = d5, account = d6, hardware = d8;

    const int MINUTES_PER_TICKET = 20;
    int networkTime  = network  * MINUTES_PER_TICKET;
    int labTime      = lab      * MINUTES_PER_TICKET;
    int lmsTime      = lms      * MINUTES_PER_TICKET;
    int accountTime  = account  * MINUTES_PER_TICKET;
    int hardwareTime = hardware * MINUTES_PER_TICKET;

    int lightCount = 0, moderateCount = 0, heavyCount = 0;

    cout << "---- University IT Helpdesk WorkLoad Report ----" << endl;
    cout << left << setw(24) << "Unit" << setw(16) << "Total Tickets"
         << setw(24) << "Resolution Time" << "Status" << endl;

    cout << left << setw(24) << "Network Support:" << setw(16) << network << setw(24) << networkTime;
    if (network >= 7)      { cout << "HEAVY";    heavyCount++; }
    else if (network >= 4) { cout << "MODERATE"; moderateCount++; }
    else                   { cout << "LIGHT";    lightCount++; }
    cout << endl;

    cout << left << setw(24) << "Computer Lab Support:" << setw(16) << lab << setw(24) << labTime;
    if (lab >= 7)      { cout << "HEAVY";    heavyCount++; }
    else if (lab >= 4) { cout << "MODERATE"; moderateCount++; }
    else               { cout << "LIGHT";    lightCount++; }
    cout << endl;

    cout << left << setw(24) << "LMS Support:" << setw(16) << lms << setw(24) << lmsTime;
    if (lms >= 7)      { cout << "HEAVY";    heavyCount++; }
    else if (lms >= 4) { cout << "MODERATE"; moderateCount++; }
    else               { cout << "LIGHT";    lightCount++; }
    cout << endl;

    cout << left << setw(24) << "Account Support:" << setw(16) << account << setw(24) << accountTime;
    if (account >= 7)      { cout << "HEAVY";    heavyCount++; }
    else if (account >= 4) { cout << "MODERATE"; moderateCount++; }
    else                   { cout << "LIGHT";    lightCount++; }
    cout << endl;

    cout << left << setw(24) << "Hardware Support:" << setw(16) << hardware << setw(24) << hardwareTime;
    if (hardware >= 7)      { cout << "HEAVY";    heavyCount++; }
    else if (hardware >= 4) { cout << "MODERATE"; moderateCount++; }
    else                    { cout << "LIGHT";    lightCount++; }
    cout << endl << endl;

    cout << "===== SUMMARY =====" << endl;
    cout << "LIGHT desks    : " << lightCount << endl;
    cout << "MODERATE desks : " << moderateCount << endl;
    cout << "HEAVY desks    : " << heavyCount << endl << endl;

    return 0;
}
