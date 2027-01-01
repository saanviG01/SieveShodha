from test_server import configure

if __name__ == "__main__":
    configure()
    from app.memory_worker import main

    main()
