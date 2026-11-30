// CS201P Assignment 1 (Fall 2026) - reference solution
// Community Water Refill Depot billing system
#include <iostream>
#include <string>
using namespace std;

int main()
{
    const string studentName = "Your Full Name";
    const string studentId   = "BC123456789";
    long idNumber = 123456789;          // numeric part of the student ID

    const int RATE_5L  = 70;
    const int RATE_19L = 180;
    const int DISCOUNT_MIN_QTY = 50;

    cout << "Student Name: " << studentName << endl;
    cout << "Student ID  : " << studentId << endl << endl;

    // Extract the last five digits (5th..9th from the left) with % and /
    int digits[5];
    long n = idNumber % 100000;
    for (int i = 4; i >= 0; i--)
    {
        digits[i] = n % 10;
        n = n / 10;
    }

    int totalQty = 0;
    double totalOriginal = 0, totalDiscount = 0, totalFinal = 0;

    cout << "===== COMMUNITY WATER REFILL DEPOT - DAILY REPORT =====" << endl << endl;
    cout << "Order\tQuantity\tPackage Type\t\tOriginal(Rs.)\tDiscount\tFinal(Rs.)" << endl;
    cout << "--------------------------------------------------------------------------------" << endl;

    for (int i = 0; i < 5; i++)
    {
        int qty = digits[i] * 10;
        string package;
        int rate;
        if (i < 3)
        {
            package = "5-Litre Container ";
            rate = RATE_5L;
        }
        else
        {
            package = "19-Litre Container";
            rate = RATE_19L;
        }

        double original = qty * rate;
        double discount;
        if (qty >= DISCOUNT_MIN_QTY)
            discount = original * 0.10;
        else
            discount = 0;
        double finalCharge = original - discount;

        cout << (i + 1) << "\t" << qty << "\t\t" << package << "\t" << original
             << "\t\t" << discount << "\t\t" << finalCharge << endl;

        totalQty += qty;
        totalOriginal += original;
        totalDiscount += discount;
        totalFinal += finalCharge;
    }
    cout << "--------------------------------------------------------------------------------" << endl << endl;

    string status;
    if (totalFinal < 15000)
        status = "LOW SALES";
    else if (totalFinal < 30000)
        status = "NORMAL SALES";
    else
        status = "HIGH SALES";

    cout << "===== DAILY SUMMARY =====" << endl;
    cout << "Total Containers Supplied : " << totalQty << endl;
    cout << "Total Original Charges    : Rs. " << totalOriginal << endl;
    cout << "Total Discount            : Rs. " << totalDiscount << endl;
    cout << "Final Amount Collected    : Rs. " << totalFinal << endl;
    cout << "Sales Status              : " << status << endl;

    return 0;
}
