int ticket_price(int count) {
    return count * 7 + 13;
}

int main(int argc, char **argv) {
    return ticket_price(argc);
}
